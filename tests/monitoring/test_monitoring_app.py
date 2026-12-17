"""HTTP endpoints of the monitoring service."""
import asyncio
import re

import pytest
from fastapi.testclient import TestClient

from monitoring.config import ConfigError, Settings
from monitoring.main import create_app
from monitoring_support import (
    COMPONENT_NAMES,
    FakeClock,
    FakeProbe,
    healthy_probes,
    make_monitor,
    poll_all,
    readiness_validator,
    status_validator,
)

TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$")


def client_for(probes, clock=None, poll=True):
    monitor = make_monitor(probes, clock)
    if poll:
        asyncio.run(poll_all(monitor, probes))
    return TestClient(create_app(monitor))  # no `with`: the lifespan (polling loops) is not started


def failing_probes():
    return [FakeProbe(name, RuntimeError("password=secret")) for name in COMPONENT_NAMES]


def test_healthz_is_alive_even_when_every_probe_fails_or_nothing_was_observed():
    for probes, poll in [(failing_probes(), True), (healthy_probes(), False)]:
        response = client_for(probes, poll=poll).get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "alive"}
        assert response.headers["cache-control"] == "no-store"


def test_readyz_is_503_before_observations_and_200_after():
    probes = healthy_probes()
    before = client_for(probes, poll=False).get("/readyz")
    assert before.status_code == 503
    assert before.json() == {"status": "not_ready", "missing": COMPONENT_NAMES}
    readiness_validator().validate(before.json())

    after = client_for(probes).get("/readyz")
    assert after.status_code == 200
    assert after.json() == {"status": "ready", "missing": []}
    readiness_validator().validate(after.json())
    assert after.headers["cache-control"] == "no-store"


def test_readyz_is_ready_when_observations_are_fresh_even_if_every_component_is_down():
    assert client_for(failing_probes()).get("/readyz").status_code == 200


def test_readyz_turns_503_when_observations_go_stale():
    clock = FakeClock()
    client = client_for(healthy_probes(), clock)
    clock.advance(20)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["missing"] == COMPONENT_NAMES


def test_status_is_200_and_valid_while_everything_is_down():
    response = client_for(failing_probes()).get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    status_validator().validate(body)
    assert body["status"] == "down"
    assert "secret" not in response.text
    assert TIMESTAMP.match(body["generated_at"])
    assert all(TIMESTAMP.match(event["at"]) for event in body["events"])
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"].startswith("application/json")


def test_status_is_200_before_any_observation():
    response = client_for(healthy_probes(), poll=False).get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["status"] == "unknown"
    status_validator().validate(response.json())


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_documentation_endpoints_are_disabled(path):
    assert client_for(healthy_probes()).get(path).status_code == 404


def test_lifespan_starts_polling_and_closes_probes_at_shutdown():
    probes = healthy_probes()
    monitor = make_monitor(probes, poll_interval_seconds=0.01)
    with TestClient(create_app(monitor)) as client:
        import time

        time.sleep(0.2)
        assert client.get("/readyz").status_code == 200
    assert all(probe.calls >= 2 and probe.closed for probe in probes)


# ---------------------------------------------------------------- configuration


def full_environment() -> dict:
    return {
        "NGINX_URL": "http://nginx:8080",
        "API_1_URL": "http://api-1:8000",
        "API_2_URL": "http://api-2:8000",
        "WORKER_URL": "http://worker:8001",
        "FUNCTION_URL": "http://report-generator:8080",
        "RABBITMQ_URL": "amqp://user:rabbit-secret@rabbitmq/",
        "MONGODB_MONITOR_URI": "mongodb://monitor:mongo-secret@mongo1/?replicaSet=rs0",
        "S3_ENDPOINT": "http://minio:9000",
        "S3_ACCESS_KEY_ID": "key-id-secret",
        "S3_SECRET_ACCESS_KEY": "s3-secret",
        "REPORT_BUCKET": "reports",
    }


def test_settings_defaults():
    settings = Settings.from_env(full_environment())
    assert settings.poll_interval_seconds == 5.0
    assert settings.probe_timeout_seconds == 1.0
    assert settings.stale_after_seconds == 15.0
    assert settings.mongodb_database == "linqo"
    assert settings.mongodb_members == ("mongo1:27017", "mongo2:27017", "mongo3:27017")


def test_settings_overrides():
    environment = {**full_environment(), "POLL_INTERVAL_SECONDS": "2", "MONGODB_MEMBERS": "a:1, b:2"}
    settings = Settings.from_env(environment)
    assert settings.poll_interval_seconds == 2.0
    assert settings.mongodb_members == ("a:1", "b:2")


@pytest.mark.parametrize("name", sorted(full_environment()))
def test_missing_variable_is_named_but_no_value_is_printed(name):
    environment = full_environment()
    del environment[name]
    with pytest.raises(ConfigError) as error:
        Settings.from_env(environment)
    assert name in str(error.value)
    assert "secret" not in str(error.value)


def test_invalid_number_names_the_variable_only():
    with pytest.raises(ConfigError) as error:
        Settings.from_env({**full_environment(), "STALE_AFTER_SECONDS": "abc-secret"})
    assert "STALE_AFTER_SECONDS" in str(error.value)
    assert "abc-secret" not in str(error.value)


def test_create_app_without_environment_fails_at_start(monkeypatch):
    for name in full_environment():
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ConfigError):
        create_app()
