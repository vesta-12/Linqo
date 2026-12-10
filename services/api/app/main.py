"""FastAPI factory with generic lifecycle only; contract-dependent routes remain gated."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import Settings, load_settings
from .logging_config import LOGGER, RequestLoggingMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = load_settings() if settings is None else settings

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.lifecycle = "running"
        LOGGER.info("application_started", extra={"event": "application_started", "instance_id": configured.instance_id})
        try:
            yield
        finally:
            application.state.lifecycle = "stopped"
            LOGGER.info("application_stopped", extra={"event": "application_stopped", "instance_id": configured.instance_id})

    application = FastAPI(title="Linqo application foundation", docs_url=None,
                          redoc_url=None, openapi_url=None, lifespan=lifespan)
    application.state.settings = configured
    application.state.lifecycle = "created"
    application.add_middleware(RequestLoggingMiddleware, instance_id=configured.instance_id)
    return application
