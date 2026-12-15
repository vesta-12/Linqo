"""HTTP surface of the monitoring service."""
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .config import Settings
from .metrics import CONTENT_TYPE, render_metrics
from .monitor import Monitor
from .probes import HttpClient, build_probes


def json_response(body: dict, status_code: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status_code, headers={"Cache-Control": "no-store"})


def configure_logging() -> None:
    """Transitions are logged as one JSON object per line on stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger = logging.getLogger("monitoring")
    logger.handlers[:] = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    # These libraries print tracebacks for every lost connection. The monitor already
    # logs the transition itself, without connection details.
    for library in ("aio_pika", "aiormq"):
        logging.getLogger(library).setLevel(logging.CRITICAL + 1)


def build_monitor(settings: Settings, resources: AsyncExitStack) -> Monitor:
    # The HTTP session must be created inside the running event loop, hence not at import time.
    http = HttpClient()
    resources.push_async_callback(http.close)
    return Monitor(
        build_probes(settings, http),
        poll_interval_seconds=settings.poll_interval_seconds,
        probe_timeout_seconds=settings.probe_timeout_seconds,
        stale_after_seconds=settings.stale_after_seconds,
    )


def create_app(monitor: Monitor | None = None, settings: Settings | None = None) -> FastAPI:
    """Pass a monitor in tests. Otherwise settings come from the environment, and a
    missing variable stops the process here, before the server starts."""
    if monitor is None:
        settings = settings or Settings.from_env()
        configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resources = AsyncExitStack()
        active = monitor or build_monitor(settings, resources)
        app.state.monitor = active
        active.start()
        try:
            yield
        finally:
            await active.stop()
            await resources.aclose()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.monitor = monitor

    @app.get("/healthz")
    async def healthz() -> JSONResponse:
        # Never touches an observed component.
        return json_response({"status": "alive"})

    @app.get("/readyz")
    async def readyz(request: Request) -> JSONResponse:
        missing = request.app.state.monitor.missing_components()
        if missing:
            return json_response({"status": "not_ready", "missing": missing}, 503)
        return json_response({"status": "ready", "missing": []})

    @app.get("/api/v1/status")
    async def status(request: Request) -> JSONResponse:
        return json_response(request.app.state.monitor.snapshot())

    @app.get("/metrics")
    async def metrics(request: Request) -> Response:
        body = render_metrics(request.app.state.monitor.snapshot())
        return Response(body, media_type=CONTENT_TYPE, headers={"Cache-Control": "no-store"})

    return app
