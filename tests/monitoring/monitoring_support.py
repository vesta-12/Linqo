"""Shared helpers for the monitoring tests: fake clock, fake probes, local HTTP servers."""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from aiohttp import web
from jsonschema import Draft202012Validator

from monitoring.monitor import Monitor
from monitoring.probes import Observation, Probe

CONTRACT = Path(__file__).resolve().parents[2] / "api" / "monitoring.yaml"
COMPONENT_NAMES = ["nginx", "api-1", "api-2", "rabbitmq", "mongodb", "worker", "report-generator", "minio"]


class FakeClock:
    """Monotonic clock and wall clock that only move when a test says so."""

    def __init__(self) -> None:
        self.seconds = 1000.0

    def monotonic(self) -> float:
        return self.seconds

    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=self.seconds - 1000)

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


class FakeProbe(Probe):
    """Returns whatever `outcome` says: an Observation, an exception to raise, or a coroutine function."""

    def __init__(self, name: str, outcome=None) -> None:
        self.name = name
        self.outcome = outcome or Observation("up", None, {})
        self.calls = 0
        self.closed = False

    async def check(self, details: dict) -> Observation:
        self.calls += 1
        outcome = self.outcome
        if callable(outcome):
            outcome = await outcome(details)
        if isinstance(outcome, BaseException):
            raise outcome
        details.update(outcome.details)
        return Observation(outcome.status, outcome.error, details)

    async def close(self) -> None:
        self.closed = True


def healthy_probes() -> list[FakeProbe]:
    return [FakeProbe(name) for name in COMPONENT_NAMES]


def make_monitor(probes, clock: FakeClock | None = None, **options) -> Monitor:
    clock = clock or FakeClock()
    return Monitor(probes, clock=clock.monotonic, now=clock.now, **options)


async def poll_all(monitor: Monitor, probes) -> None:
    for probe in probes:
        await monitor.poll_once(probe)


def status_validator() -> Draft202012Validator:
    spec = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    return Draft202012Validator({"$ref": "#/components/schemas/SystemStatus", "components": spec["components"]})


def readiness_validator() -> Draft202012Validator:
    spec = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    return Draft202012Validator({"$ref": "#/components/schemas/Readiness", "components": spec["components"]})


@asynccontextmanager
async def dropping_server():
    """A server that closes every connection at once: the component is there but unusable.

    A closed port would do too, but Windows takes over a second to refuse a connection.
    """

    async def hang_up(reader, writer):
        writer.close()

    server = await asyncio.start_server(hang_up, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.close()
        await server.wait_closed()


def json_handler(body, status: int = 200):
    async def handle(request: web.Request) -> web.Response:
        return web.Response(text=json.dumps(body), status=status, content_type="application/json")

    return handle


async def hang(request: web.Request) -> web.Response:
    await asyncio.sleep(30)
    return web.Response(text="late")


@asynccontextmanager
async def serve(routes: dict):
    """Local aiohttp server on 127.0.0.1. `routes` maps a path to a handler."""
    app = web.Application()
    for path, handler in routes.items():
        app.router.add_get(path, handler)
    runner = web.AppRunner(app, handler_cancellation=True, shutdown_timeout=0.1)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        await runner.cleanup()
