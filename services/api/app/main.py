"""Stateless API factory; real dependencies by default, explicit test doubles only."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from .config import Settings, load_settings, ConfigurationError
from .errors import ApiError, error_response
from .logging_config import LOGGER, RequestLoggingMiddleware
from .repository import MongoLinkRepository
from pymongo.errors import PyMongoError
from .messaging import RabbitClickPublisher
from .links import LinkService, generate_code
from .request_policy import RequestPolicyMiddleware
from .routes import router
from .business_repository import MongoBusinessRepository
from .object_storage import S3ReportStorage
from .reports import ReportService
from .probes import ProbeService

def create_app(settings: Settings | None = None, *, repository=None, publisher=None, code_generator=generate_code, report_repository=None, storage=None) -> FastAPI:
    configured = load_settings() if settings is None else settings
    missing = []
    if repository is None and configured.mongodb_uri is None:
        missing.append("mongodb_uri")
    if publisher is None and configured.rabbitmq_url is None:
        missing.append("rabbitmq_url")
    if missing:
        raise ConfigurationError("Invalid application configuration: " + ", ".join(missing))
    owns_repository = repository is None
    try:
        repository = MongoLinkRepository(configured) if repository is None else repository
    except (PyMongoError, ValueError):
        raise ConfigurationError("Invalid application configuration: mongodb_uri") from None
    if report_repository is None:
        if not isinstance(repository, MongoLinkRepository):
            raise ConfigurationError("Explicit report_repository required with a test link repository")
        report_repository = MongoBusinessRepository(configured, repository.client)
    storage = S3ReportStorage(configured) if storage is None else storage
    publisher = RabbitClickPublisher(configured) if publisher is None else publisher

    @asynccontextmanager
    async def lifespan(application):
        application.state.lifecycle = "running"
        LOGGER.info("application_started", extra={"event":"application_started","instance_id":configured.instance_id})
        try:
            yield
        finally:
            if owns_repository:
                await repository.close()
            application.state.lifecycle = "stopped"
            LOGGER.info("application_stopped", extra={"event":"application_stopped","instance_id":configured.instance_id})

    application = FastAPI(title="Linqo", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    application.state.settings = configured
    application.state.lifecycle = "created"
    application.state.service = LinkService(configured,repository,publisher,code_generator)
    application.state.reports = ReportService(configured, application.state.service, report_repository, publisher, storage)
    application.state.probes = ProbeService(configured,repository,publisher)
    application.include_router(router)

    @application.exception_handler(ApiError)
    async def api_error(request,error):
        return error_response(configured.instance_id,error.status,error.code,error.message)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request,error):
        malformed = any(item["type"] == "json_invalid" for item in error.errors())
        return error_response(configured.instance_id,400 if malformed else 422,
                              "MALFORMED_JSON" if malformed else "INVALID_REQUEST",
                              "Malformed JSON." if malformed else "The request does not match the contract.")

    @application.exception_handler(HTTPException)
    async def http_error(request,error):
        return error_response(configured.instance_id,error.status_code,"INVALID_REQUEST","The route or method is unavailable.")

    @application.exception_handler(Exception)
    async def internal_error(request,error):
        return error_response(configured.instance_id,500,"INTERNAL_ERROR","An internal error occurred.")

    application.add_middleware(RequestPolicyMiddleware,instance_id=configured.instance_id,timeout=configured.request_timeout)
    application.add_middleware(RequestLoggingMiddleware,instance_id=configured.instance_id)
    return application
