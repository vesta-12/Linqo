"""Monitor state: one polling loop per component, events and the aggregate status."""
import asyncio
import json
import logging
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime

from .probes import Observation, Probe, run_probe

logger = logging.getLogger("monitoring")

MAX_EVENTS = 200
EVENTS_RETURNED = 50
MEMBER_PREFIX = "mongo"  # details keys such as mongo1 hold one replica set member's role
CRITICAL_COMPONENTS = ("nginx", "mongodb", "rabbitmq")
API_COMPONENTS = ("api-1", "api-2")


def utc_now() -> datetime:
    return datetime.now(UTC)


def format_utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class Record:
    """The last finished check of one component."""

    observation: Observation
    checked_at: datetime
    seen_at: float  # monotonic clock, so wall clock jumps cannot make a record stale
    duration_ms: int


@dataclass(frozen=True)
class Event:
    at: datetime
    type: str
    component: str
    from_value: str | None
    to_value: str | None

    def as_json(self) -> dict:
        return {
            "at": format_utc(self.at),
            "type": self.type,
            "component": self.component,
            "from": self.from_value,
            "to": self.to_value,
        }


def aggregate_status(statuses: Mapping[str, str]) -> str:
    """unknown if all unknown; down if a critical part is down; up if all up; else degraded."""
    if all(status == "unknown" for status in statuses.values()):
        return "unknown"
    critical_down = any(statuses.get(name) == "down" for name in CRITICAL_COMPONENTS)
    both_apis_down = all(statuses.get(name) == "down" for name in API_COMPONENTS)
    if critical_down or both_apis_down:
        return "down"
    if all(status == "up" for status in statuses.values()):
        return "up"
    return "degraded"


class Monitor:
    def __init__(
        self,
        probes: Sequence[Probe],
        *,
        poll_interval_seconds: float = 5.0,
        probe_timeout_seconds: float = 1.0,
        stale_after_seconds: float = 15.0,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._probes = list(probes)
        self._poll_interval = poll_interval_seconds
        self._probe_timeout = probe_timeout_seconds
        self._stale_after = stale_after_seconds
        self._clock = clock
        self._now = now
        self._records: dict[str, Record] = {}
        self._events: deque[Event] = deque(maxlen=MAX_EVENTS)
        self._member_roles: dict[str, str] = {}
        self._last_primary: str | None = None
        self._tasks: list[asyncio.Task] = []

    # ------------------------------------------------------------ polling

    def start(self) -> None:
        """One independent loop per component, so a slow probe delays only itself."""
        for probe in self._probes:
            task = asyncio.create_task(self._poll_forever(probe), name=f"poll-{probe.name}")
            self._tasks.append(task)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        for probe in self._probes:
            with suppress(Exception):
                await probe.close()

    async def _poll_forever(self, probe: Probe) -> None:
        while True:
            await self.poll_once(probe)
            await asyncio.sleep(self._poll_interval)

    async def poll_once(self, probe: Probe) -> None:
        started = self._clock()
        observation = await run_probe(probe, self._probe_timeout)
        finished = self._clock()
        duration_ms = max(0, round((finished - started) * 1000))
        self._record(probe.name, observation, finished, duration_ms)

    # ------------------------------------------------------------ recording

    def _record(self, name: str, observation: Observation, seen_at: float, duration_ms: int) -> None:
        previous = self._records.get(name)
        self._records[name] = Record(observation, self._now(), seen_at, duration_ms)
        previous_status = previous.observation.status if previous else None
        if observation.status != previous_status:
            self._add_event("status_changed", name, previous_status, observation.status, observation.error, observation.cause)
        if name == "mongodb":
            self._record_replica_set_events(observation.details)

    def _record_replica_set_events(self, details: Mapping) -> None:
        for key, role in details.items():
            if not key.startswith(MEMBER_PREFIX) or not isinstance(role, str):
                continue
            previous_role = self._member_roles.get(key)
            if role != previous_role:
                self._member_roles[key] = role
                self._add_event("status_changed", f"mongodb/{key}", previous_role, role)
        primary = details.get("primary")
        if primary is not None and primary != self._last_primary:
            self._add_event("primary_changed", "mongodb", self._last_primary, primary)
            self._last_primary = primary

    def _add_event(
        self,
        event_type: str,
        component: str,
        from_value: str | None,
        to_value: str | None,
        error: str | None = None,
        cause: str | None = None,
    ) -> None:
        self._events.append(Event(self._now(), event_type, component, from_value, to_value))
        entry = {"event": event_type, "component": component, "from": from_value, "to": to_value}
        if error:
            entry["error"] = error
        if cause:
            entry["exception"] = cause
        logger.info(json.dumps(entry))

    # ------------------------------------------------------------ reading

    def _is_stale(self, record: Record, now: float) -> bool:
        return now - record.seen_at > self._stale_after

    def _component_view(self, name: str, now: float) -> dict:
        record = self._records.get(name)
        if record is None:
            return {"name": name, "status": "unknown", "checked_at": None, "duration_ms": None, "error": None, "details": {}}
        stale = self._is_stale(record, now)
        return {
            "name": name,
            "status": "unknown" if stale else record.observation.status,
            "checked_at": format_utc(record.checked_at),
            "duration_ms": record.duration_ms,
            "error": "stale" if stale else record.observation.error,
            "details": dict(record.observation.details),
        }

    def snapshot(self) -> dict:
        now = self._clock()
        components = [self._component_view(probe.name, now) for probe in self._probes]
        statuses = {component["name"]: component["status"] for component in components}
        newest_first = list(reversed(self._events))[:EVENTS_RETURNED]
        return {
            "status": aggregate_status(statuses),
            "generated_at": format_utc(self._now()),
            "poll_interval_seconds": self._poll_interval,
            "stale_after_seconds": self._stale_after,
            "components": components,
            "events": [event.as_json() for event in newest_first],
        }

    def missing_components(self) -> list[str]:
        """Components with no observation yet or only a stale one."""
        now = self._clock()
        missing = []
        for probe in self._probes:
            record = self._records.get(probe.name)
            if record is None or self._is_stale(record, now):
                missing.append(probe.name)
        return missing
