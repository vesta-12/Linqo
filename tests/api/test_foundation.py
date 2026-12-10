"""Foundation behaviors only; temporary test routes are never part of production app."""
import json
import logging

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import ConfigurationError, Settings, load_settings
from app.dependencies import get_settings
from app.logging_config import JsonFormatter
from fakes import create_test_app as create_app
from fakes import MemoryLinks, RecordingPublisher

def make_app(settings=None):
    return create_app(settings,repository=MemoryLinks(),publisher=RecordingPublisher())


def test_factory_creates_distinct_contract_routed_applications():
    first, second = make_app(Settings()), make_app(Settings())
    assert first is not second
    paths = first.openapi()["paths"]
    assert paths == second.openapi()["paths"]
    assert {path: set(operations) for path, operations in paths.items()} == {
        "/api/v1/links": {"post","get"}, "/api/v1/links/{code}": {"get"}, "/r/{code}": {"get"},
        "/api/v1/links/{code}/analytics": {"get"}, "/api/v1/links/{code}/reports": {"post"},
        "/api/v1/reports": {"get"}, "/healthz": {"get"}, "/readyz": {"get"},
        "/api/v1/reports/{job_id}": {"get"}, "/api/v1/reports/{job_id}/download": {"get"}}


def test_configuration_defaults_and_unrelated_secrets_are_ignored():
    assert load_settings({"RABBITMQ_DEFAULT_PASS": "unused-sensitive-value"}) == Settings()


def test_environment_is_loaded_per_factory_without_global_cache(monkeypatch):
    monkeypatch.setenv("LINQO_INSTANCE_ID", "api-one")
    first = make_app()
    monkeypatch.setenv("LINQO_INSTANCE_ID", "api-two")
    monkeypatch.setenv("LINQO_ENVIRONMENT", "production")
    second = make_app()
    assert first.state.settings == Settings(instance_id="api-one")
    assert second.state.settings == Settings(instance_id="api-two", environment="production")


@pytest.mark.parametrize("value", ["", "bad identity", "bad/identity", "x" * 65])
def test_invalid_instance_configuration_is_rejected_without_values(value):
    with pytest.raises(ConfigurationError) as error:
        load_settings({"LINQO_INSTANCE_ID": value})
    assert str(error.value) == "Invalid application configuration: instance_id"
    assert error.value.__suppress_context__


def test_unknown_environment_fails_without_logging_the_value():
    with pytest.raises(ConfigurationError) as error:
        load_settings({"LINQO_ENVIRONMENT": "sensitive-invalid-mode"})
    assert str(error.value) == "Invalid application configuration: environment"


def test_valid_instance_identifier_boundaries():
    assert load_settings({"LINQO_INSTANCE_ID": "a"}).instance_id == "a"
    assert load_settings({"LINQO_INSTANCE_ID": "a" * 64}).instance_id == "a" * 64


def test_settings_cannot_be_mutated():
    settings = Settings()
    with pytest.raises(ValidationError):
        settings.instance_id = "changed"


def test_lifecycle_runs_start_and_stop_with_instance_context(app, caplog):
    caplog.set_level(logging.INFO, logger="linqo.api")
    assert app.state.lifecycle == "created"
    with TestClient(app):
        assert app.state.lifecycle == "running"
    assert app.state.lifecycle == "stopped"
    events = [(record.event, record.instance_id) for record in caplog.records if record.name == "linqo.api"]
    assert events == [("application_started", "api-test"), ("application_stopped", "api-test")]


def test_dependency_override_is_local_to_one_application():
    first = make_app(Settings(instance_id="api-one"))
    second = make_app(Settings(instance_id="api-two"))

    def test_configuration(settings: Settings = Depends(get_settings)):
        return {"test_instance": settings.instance_id}

    for application in [first, second]:
        application.add_api_route("/_test/configuration", test_configuration)
    first.dependency_overrides[get_settings] = lambda: Settings(instance_id="override-one")
    with TestClient(first) as a, TestClient(second) as b:
        assert a.get("/_test/configuration").json() == {"test_instance": "override-one"}
        assert b.get("/_test/configuration").json() == {"test_instance": "api-two"}
    assert second.dependency_overrides == {}


@pytest.mark.parametrize("path", ["/", "/docs", "/openapi.json"])
def test_unregistered_paths_and_documentation_use_consistent_errors(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json() == {"error":{"code":"INVALID_REQUEST","message":"The route or method is unavailable."},"served_by":"api-test"}


def test_request_logs_omit_url_query_headers_and_body(client, caplog):
    caplog.set_level(logging.INFO, logger="linqo.api")
    marker = "private-request-canary"
    response = client.post("/" + marker + "?token=" + marker,
                           headers={"Authorization": "Bearer " + marker}, json={"password": marker})
    assert response.status_code == 404
    records = [r for r in caplog.records if r.name == "linqo.api" and getattr(r, "event", "") == "request_completed"]
    assert len(records) == 1
    rendered = JsonFormatter().format(records[0])
    assert marker not in rendered
    assert json.loads(rendered)["status_code"] == 404
    assert json.loads(rendered)["instance_id"] == "api-test"


def test_unhandled_error_logs_type_without_exception_text(app, caplog):
    caplog.set_level(logging.INFO, logger="linqo.api")

    def fail():
        raise RuntimeError("private-exception-canary")

    app.add_api_route("/_test/failure", fail)
    with TestClient(app, raise_server_exceptions=False) as active:
        response = active.get("/_test/failure")
    assert response.status_code == 500
    assert "private-exception-canary" not in response.text
    errors = [r for r in caplog.records if getattr(r, "event", "") == "request_failed"]
    assert len(errors) == 1
    rendered = JsonFormatter().format(errors[0])
    assert "private-exception-canary" not in rendered
    assert json.loads(rendered)["error_type"] == "RuntimeError"


def test_formatter_ignores_arbitrary_message_extra_and_exception_values():
    marker = "private-log-canary"
    record = logging.LogRecord("third.party", logging.ERROR, "", 1, marker, (), None)
    record.password = marker
    record.exc_info = (ValueError, ValueError(marker), None)
    value = JsonFormatter().format(record)
    assert marker not in value
    assert json.loads(value)["logger"] == "runtime"
    assert json.loads(value)["error_type"] == "ValueError"
