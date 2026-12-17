"""Monitor state: staleness, aggregation, events, isolation of the polling loops."""
import asyncio
import json
import logging

import pytest

from monitoring.monitor import EVENTS_RETURNED, MAX_EVENTS, aggregate_status
from monitoring.probes import ApiProbe, HttpClient, Observation
from monitoring_support import (
    COMPONENT_NAMES,
    FakeClock,
    FakeProbe,
    dropping_server,
    healthy_probes,
    make_monitor,
    poll_all,
    status_validator,
)


def by_name(snapshot: dict) -> dict:
    return {component["name"]: component for component in snapshot["components"]}


def polled_once(probes, clock=None, **options):
    monitor = make_monitor(probes, clock, **options)
    asyncio.run(poll_all(monitor, probes))
    return monitor


# ---------------------------------------------------------------- snapshot shape


def test_nothing_observed_yet_is_all_unknown():
    snapshot = make_monitor(healthy_probes()).snapshot()
    assert snapshot["status"] == "unknown"
    assert snapshot["events"] == []
    for component in snapshot["components"]:
        assert component["status"] == "unknown"
        assert component["checked_at"] is None
        assert component["duration_ms"] is None
        assert component["error"] is None
        assert component["details"] == {}
    status_validator().validate(snapshot)


def test_healthy_snapshot_matches_contract():
    snapshot = polled_once(healthy_probes()).snapshot()
    status_validator().validate(snapshot)
    assert snapshot["status"] == "up"
    assert [component["name"] for component in snapshot["components"]] == COMPONENT_NAMES
    assert snapshot["poll_interval_seconds"] == 5.0
    assert snapshot["stale_after_seconds"] == 15.0
    assert snapshot["generated_at"].endswith("Z")
    assert snapshot["components"][0]["checked_at"].endswith("Z")


def test_duration_is_measured_on_the_injected_clock():
    clock = FakeClock()

    async def slow(details):
        clock.advance(0.25)
        return Observation("up", None, {})

    probe = FakeProbe("nginx", slow)
    snapshot = polled_once([probe], clock).snapshot()
    assert snapshot["components"][0]["duration_ms"] == 250


# ---------------------------------------------------------------- staleness


def test_stale_observation_becomes_unknown_but_keeps_checked_at_and_details():
    clock = FakeClock()
    probe = FakeProbe("nginx", Observation("up", None, {"routes_to_api": True}))
    monitor = polled_once([probe], clock)
    fresh = monitor.snapshot()["components"][0]
    clock.advance(15)  # exactly at the limit: still fresh
    assert monitor.snapshot()["components"][0]["status"] == "up"
    clock.advance(0.1)
    stale = monitor.snapshot()["components"][0]
    assert stale["status"] == "unknown"
    assert stale["error"] == "stale"
    assert stale["checked_at"] == fresh["checked_at"]
    assert stale["details"] == {"routes_to_api": True}
    assert monitor.missing_components() == ["nginx"]


def test_becoming_stale_does_not_create_an_event():
    clock = FakeClock()
    monitor = polled_once([FakeProbe("nginx")], clock)
    clock.advance(60)
    monitor.snapshot()
    assert len(monitor.snapshot()["events"]) == 1  # only the first observation


def test_new_observation_makes_a_stale_component_fresh_again():
    clock = FakeClock()
    probe = FakeProbe("nginx")
    monitor = polled_once([probe], clock)
    clock.advance(60)
    asyncio.run(monitor.poll_once(probe))
    assert monitor.snapshot()["components"][0]["status"] == "up"
    assert monitor.missing_components() == []


# ---------------------------------------------------------------- aggregation


def statuses(**overrides: str) -> dict:
    return {name: overrides.get(name.replace("-", "_"), "up") for name in COMPONENT_NAMES}


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "up"),
        ({"minio": "down"}, "degraded"),
        ({"worker": "down"}, "degraded"),
        ({"report_generator": "degraded"}, "degraded"),
        ({"api_1": "down"}, "degraded"),
        ({"api_2": "down"}, "degraded"),
        ({"api_1": "down", "api_2": "down"}, "down"),
        ({"api_1": "down", "api_2": "degraded"}, "degraded"),
        ({"nginx": "down"}, "down"),
        ({"mongodb": "down"}, "down"),
        ({"rabbitmq": "down"}, "down"),
        ({"nginx": "degraded"}, "degraded"),
        ({"mongodb": "degraded"}, "degraded"),
        ({"worker": "unknown"}, "degraded"),
        ({"nginx": "unknown"}, "degraded"),
    ],
)
def test_aggregate_status_table(overrides, expected):
    assert aggregate_status(statuses(**overrides)) == expected


def test_aggregate_all_unknown_is_unknown():
    assert aggregate_status({name: "unknown" for name in COMPONENT_NAMES}) == "unknown"


def test_aggregate_uses_staleness_at_read_time():
    clock = FakeClock()
    probes = healthy_probes()
    monitor = polled_once(probes, clock)
    assert monitor.snapshot()["status"] == "up"
    clock.advance(100)
    assert monitor.snapshot()["status"] == "unknown"


# ---------------------------------------------------------------- events


def event_tuples(monitor):
    return [(e["type"], e["component"], e["from"], e["to"]) for e in monitor.snapshot()["events"]]


def test_first_observation_and_changes_create_events_newest_first():
    probe = FakeProbe("api-1", Observation("up", None, {}))
    monitor = polled_once([probe])
    assert event_tuples(monitor) == [("status_changed", "api-1", None, "up")]
    asyncio.run(monitor.poll_once(probe))  # no change, no event
    assert len(event_tuples(monitor)) == 1
    probe.outcome = Observation("down", "unreachable", {})
    asyncio.run(monitor.poll_once(probe))
    assert event_tuples(monitor) == [
        ("status_changed", "api-1", "up", "down"),
        ("status_changed", "api-1", None, "up"),
    ]


def mongo(primary, roles, status="up"):
    details = {"primary": primary, "majority_write": True, **roles}
    return Observation(status, None, details)


def test_primary_and_member_events():
    probe = FakeProbe("mongodb", mongo("mongo1", {"mongo1": "primary", "mongo2": "secondary", "mongo3": "secondary"}))
    monitor = polled_once([probe])
    assert ("primary_changed", "mongodb", None, "mongo1") in event_tuples(monitor)
    assert ("status_changed", "mongodb/mongo1", None, "primary") in event_tuples(monitor)

    # Failover: mongo1 disappears, mongo2 is elected.
    probe.outcome = mongo("mongo2", {"mongo1": "unreachable", "mongo2": "primary", "mongo3": "secondary"}, "degraded")
    asyncio.run(monitor.poll_once(probe))
    events = event_tuples(monitor)
    assert ("primary_changed", "mongodb", "mongo1", "mongo2") in events
    assert ("status_changed", "mongodb/mongo1", "primary", "unreachable") in events
    assert ("status_changed", "mongodb/mongo2", "secondary", "primary") in events
    assert ("status_changed", "mongodb", "up", "degraded") in events


def test_losing_the_primary_is_not_a_primary_change_and_return_of_same_primary_is_quiet():
    probe = FakeProbe("mongodb", mongo("mongo1", {"mongo1": "primary", "mongo2": "secondary", "mongo3": "secondary"}))
    monitor = polled_once([probe])
    probe.outcome = mongo(None, {"mongo1": "unreachable", "mongo2": "secondary", "mongo3": "secondary"}, "degraded")
    asyncio.run(monitor.poll_once(probe))
    probe.outcome = mongo("mongo1", {"mongo1": "primary", "mongo2": "secondary", "mongo3": "secondary"})
    asyncio.run(monitor.poll_once(probe))
    primary_events = [e for e in event_tuples(monitor) if e[0] == "primary_changed"]
    assert primary_events == [("primary_changed", "mongodb", None, "mongo1")]


def test_events_are_capped_and_response_returns_the_newest_fifty():
    probe = FakeProbe("api-1")
    monitor = polled_once([probe])
    for index in range(MAX_EVENTS + 50):
        probe.outcome = Observation("down" if index % 2 == 0 else "up", None, {})
        asyncio.run(monitor.poll_once(probe))
    assert len(monitor._events) == MAX_EVENTS
    events = monitor.snapshot()["events"]
    assert len(events) == EVENTS_RETURNED
    clock_order = [event["at"] for event in events]
    assert clock_order == sorted(clock_order, reverse=True)


def test_events_validate_against_contract():
    probe = FakeProbe("mongodb", mongo("mongo1", {"mongo1": "primary", "mongo2": "secondary", "mongo3": "secondary"}))
    others = [FakeProbe(name) for name in COMPONENT_NAMES if name != "mongodb"]
    snapshot = polled_once([probe, *others]).snapshot()
    assert len(snapshot["events"]) >= 5
    status_validator().validate(snapshot)


# ---------------------------------------------------------------- isolation and failures


def test_probe_exception_becomes_an_observation_and_does_not_leak_text(caplog):
    caplog.set_level(logging.INFO, logger="monitoring")
    secret = "password=hunter2 host=db.internal"
    probe = FakeProbe("minio", RuntimeError(secret))
    monitor = polled_once([probe])
    component = monitor.snapshot()["components"][0]
    assert (component["status"], component["error"]) == ("down", "check_failed")
    everything = json.dumps(monitor.snapshot()) + caplog.text
    assert "hunter2" not in everything
    assert "db.internal" not in everything
    entry = json.loads(caplog.records[0].getMessage())
    assert entry == {"event": "status_changed", "component": "minio", "from": None, "to": "down", "error": "check_failed", "exception": "RuntimeError"}


def test_unreachable_component_does_not_expose_host_or_credentials():
    async def scenario():
        http = HttpClient()
        try:
            async with dropping_server() as url:
                secret_url = url.replace("http://", "http://user:topsecret@")
                probe = ApiProbe(http, "api-1", secret_url)
                monitor = make_monitor([probe], probe_timeout_seconds=0.5)
                await monitor.poll_once(probe)
                return monitor.snapshot()
        finally:
            await http.close()

    snapshot = asyncio.run(scenario())
    text = json.dumps(snapshot)
    assert snapshot["components"][0]["error"] == "unreachable"
    assert "topsecret" not in text
    assert "127.0.0.1" not in text


def test_polling_loop_survives_failing_probes_and_keeps_polling():
    async def scenario():
        failing = FakeProbe("api-1", RuntimeError("boom"))
        healthy = FakeProbe("api-2")
        monitor = make_monitor([failing, healthy], poll_interval_seconds=0.01)
        monitor.start()
        await asyncio.sleep(0.15)
        await monitor.stop()
        return failing, healthy, monitor

    failing, healthy, monitor = asyncio.run(scenario())
    assert failing.calls >= 3
    assert healthy.calls >= 3
    assert failing.closed and healthy.closed
    assert by_name(monitor.snapshot())["api-2"]["status"] == "up"


def test_one_hanging_probe_does_not_delay_the_others():
    async def hangs(details):
        await asyncio.sleep(30)

    async def scenario():
        slow = FakeProbe("nginx", hangs)
        quick = FakeProbe("api-1")
        monitor = make_monitor([slow, quick], poll_interval_seconds=0.01, probe_timeout_seconds=0.4)
        monitor.start()
        await asyncio.sleep(0.2)  # shorter than the slow probe's timeout
        quick_calls_while_slow_hangs = quick.calls
        await monitor.stop()
        return slow.calls, quick_calls_while_slow_hangs

    slow_calls, quick_calls = asyncio.run(scenario())
    assert slow_calls == 1
    assert quick_calls >= 5


def test_timeout_keeps_details_the_probe_had_already_collected():
    async def half_done(details):
        details["alive"] = True
        await asyncio.sleep(30)

    probe = FakeProbe("api-1", half_done)
    monitor = make_monitor([probe], probe_timeout_seconds=0.1)
    asyncio.run(monitor.poll_once(probe))
    component = monitor.snapshot()["components"][0]
    assert (component["status"], component["error"], component["details"]) == ("degraded", "timeout", {"alive": True})


def test_timeout_without_details_is_down():
    async def hangs(details):
        await asyncio.sleep(30)

    probe = FakeProbe("api-1", hangs)
    monitor = make_monitor([probe], probe_timeout_seconds=0.1)
    asyncio.run(monitor.poll_once(probe))
    component = monitor.snapshot()["components"][0]
    assert (component["status"], component["error"]) == ("down", "timeout")
