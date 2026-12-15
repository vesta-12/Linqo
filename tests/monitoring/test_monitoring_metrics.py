"""GET /metrics and render_metrics: Prometheus text format over Monitor.snapshot()."""
import asyncio

from fastapi.testclient import TestClient

from monitoring.main import create_app
from monitoring.metrics import CONTENT_TYPE, render_metrics
from monitoring.probes import Observation
from monitoring_support import COMPONENT_NAMES, FakeClock, FakeProbe, healthy_probes, make_monitor, poll_all

QUEUE_DETAILS = {"clicks_queued": 7, "reports_queued": 2, "dead_letters": 0}
MONGO_DETAILS = {"mongo1": "primary", "mongo2": "secondary", "mongo3": "secondary", "primary": "mongo1", "majority_write": True}


def probes_with(**outcomes) -> list[FakeProbe]:
    return [FakeProbe(name, outcomes.get(name.replace("-", "_"))) for name in COMPONENT_NAMES]


def rendered(probes, clock=None, advance=0.0, poll=True) -> str:
    clock = clock or FakeClock()
    monitor = make_monitor(probes, clock)
    if poll:
        asyncio.run(poll_all(monitor, probes))
    clock.advance(advance)
    return render_metrics(monitor.snapshot())


def sample_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith("#")]


def test_healthy_system_exports_every_gauge():
    probes = probes_with(
        rabbitmq=Observation("up", None, QUEUE_DETAILS),
        mongodb=Observation("up", None, MONGO_DETAILS),
    )
    text = rendered(probes)
    assert text.endswith("\n")
    assert "linqo_system_state 2\n" in text
    for name in COMPONENT_NAMES:
        assert f'linqo_component_state{{component="{name}"}} 2\n' in text
    assert 'linqo_component_check_duration_seconds{component="nginx"} 0.0\n' in text
    assert 'linqo_queue_messages{queue="clicks"} 7\n' in text
    assert 'linqo_queue_messages{queue="reports"} 2\n' in text
    assert 'linqo_queue_messages{queue="dead_letters"} 0\n' in text
    assert 'linqo_mongodb_member_state{member="mongo1"} 2\n' in text
    assert 'linqo_mongodb_member_state{member="mongo2"} 1\n' in text
    assert "linqo_mongodb_majority_write 1\n" in text
    for gauge in [
        "linqo_system_state",
        "linqo_component_state",
        "linqo_component_check_duration_seconds",
        "linqo_queue_messages",
        "linqo_mongodb_member_state",
        "linqo_mongodb_majority_write",
    ]:
        assert f"# HELP {gauge} " in text
        assert f"# TYPE {gauge} gauge\n" in text


def test_outage_exports_down_and_degraded_states():
    mongo = Observation("down", "unreachable", {"mongo1": "unreachable", "mongo2": "secondary", "majority_write": False})
    probes = probes_with(mongodb=mongo, worker=Observation("degraded", "check_failed", {}))
    text = rendered(probes)
    assert "linqo_system_state 0\n" in text
    assert 'linqo_component_state{component="mongodb"} 0\n' in text
    assert 'linqo_component_state{component="worker"} 1\n' in text
    assert 'linqo_mongodb_member_state{member="mongo1"} 0\n' in text
    assert 'linqo_mongodb_member_state{member="mongo2"} 1\n' in text
    assert "linqo_mongodb_majority_write 0\n" in text


def test_stale_components_keep_state_but_lose_their_facts():
    clock = FakeClock()
    probes = probes_with(
        rabbitmq=Observation("up", None, QUEUE_DETAILS),
        mongodb=Observation("up", None, MONGO_DETAILS),
    )
    text = rendered(probes, clock, advance=60)
    assert "linqo_system_state -1\n" in text
    for name in COMPONENT_NAMES:
        assert f'linqo_component_state{{component="{name}"}} -1\n' in text
    assert not [line for line in sample_lines(text) if line.split("{")[0].split(" ")[0] not in ("linqo_system_state", "linqo_component_state")]


def test_one_stale_component_does_not_hide_the_fresh_ones():
    clock = FakeClock()
    probes = probes_with(rabbitmq=Observation("up", None, QUEUE_DETAILS), mongodb=Observation("up", None, MONGO_DETAILS))
    monitor = make_monitor(probes, clock)
    asyncio.run(poll_all(monitor, [p for p in probes if p.name != "rabbitmq"]))
    asyncio.run(poll_all(monitor, [p for p in probes if p.name == "rabbitmq"]))
    clock.advance(10)
    asyncio.run(poll_all(monitor, [p for p in probes if p.name != "rabbitmq"]))
    clock.advance(10)  # rabbitmq is now 20 s old, the rest 10 s old
    text = render_metrics(monitor.snapshot())
    assert 'linqo_component_state{component="rabbitmq"} -1\n' in text
    assert "linqo_queue_messages" not in "\n".join(sample_lines(text))
    assert 'linqo_component_state{component="mongodb"} 2\n' in text
    assert "linqo_mongodb_majority_write 1\n" in text


def test_nothing_observed_yet_lists_all_components_as_unknown():
    text = rendered(healthy_probes(), poll=False)
    assert "linqo_system_state -1\n" in text
    assert len(sample_lines(text)) == 1 + len(COMPONENT_NAMES)
    assert text.endswith("\n")


def test_missing_or_null_facts_are_omitted_not_zero():
    probes = probes_with(
        rabbitmq=Observation("up", None, {"clicks_queued": None, "reports_queued": 3}),
        mongodb=Observation("up", None, {"mongo1": "primary"}),
    )
    text = rendered(probes)
    assert 'linqo_queue_messages{queue="reports"} 3\n' in text
    assert 'queue="clicks"' not in text
    assert 'queue="dead_letters"' not in text
    assert "linqo_mongodb_majority_write" not in "\n".join(sample_lines(text))


def test_null_duration_is_omitted():
    snapshot = {
        "status": "up",
        "components": [
            {"name": "nginx", "status": "up", "duration_ms": None, "details": {}},
            {"name": "minio", "status": "up", "duration_ms": 1500, "details": {}},
        ],
    }
    text = render_metrics(snapshot)
    assert 'linqo_component_check_duration_seconds{component="minio"} 1.5\n' in text
    assert 'check_duration_seconds{component="nginx"}' not in text


def test_label_values_are_escaped():
    snapshot = {
        "status": "up",
        "components": [{"name": 'we"ird\\na\nme', "status": "up", "duration_ms": 1, "details": {}}],
    }
    text = render_metrics(snapshot)
    assert r'linqo_component_state{component="we\"ird\\na\nme"} 2' in text
    assert len(text.splitlines()) == len(text.rstrip("\n").split("\n"))  # the raw newline did not split a sample


def test_endpoint_returns_text_format_and_no_store():
    probes = healthy_probes()
    monitor = make_monitor(probes)
    asyncio.run(poll_all(monitor, probes))
    response = TestClient(create_app(monitor)).get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"] == CONTENT_TYPE == "text/plain; version=0.0.4; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert response.text.startswith("# HELP linqo_system_state ")
    assert response.text.endswith("\n")
