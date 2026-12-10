"""Immutable process/dependency settings; secrets are never represented in errors."""
from collections.abc import Mapping
from typing import Literal
import os
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

from .urls import destination_url

class ConfigurationError(ValueError):
    """Sanitized configuration failure."""

class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    instance_id: str = Field(default="api-local", pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    environment: Literal["local", "test", "production"] = "local"
    public_base_url: str = "http://localhost:8080"
    mongodb_uri: SecretStr | None = None
    rabbitmq_url: SecretStr | None = None
    mongodb_database: str = Field(default="linqo", pattern=r"^[A-Za-z0-9_-]{1,63}$")
    mongodb_links_collection: str = Field(default="links", pattern=r"^[A-Za-z0-9_-]{1,63}$")
    database_timeout: float = Field(default=1.0, gt=0, le=1)
    publisher_timeout: float = Field(default=2.0, gt=0, le=2)
    request_timeout: float = Field(default=5.0, gt=0, le=5)
    collision_attempts: int = Field(default=5, ge=1, le=10)

    @field_validator("public_base_url")
    @classmethod
    def base_url(cls, value):
        value = destination_url(value)
        parts = urlsplit(value)
        if parts.query or parts.fragment:
            raise ValueError("Base URL cannot have query or fragment")
        return value.rstrip("/")

    @field_validator("mongodb_uri", "rabbitmq_url")
    @classmethod
    def dependency_uri(cls, value, info):
        if value is not None:
            prefixes = ("mongodb://", "mongodb+srv://") if info.field_name == "mongodb_uri" else ("amqp://", "amqps://")
            if not value.get_secret_value().startswith(prefixes):
                raise ValueError("Invalid dependency URI")
        return value

def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if environ is None else environ
    names = {"LINQO_INSTANCE_ID":"instance_id", "LINQO_ENVIRONMENT":"environment",
             "PUBLIC_BASE_URL":"public_base_url", "MONGODB_URI":"mongodb_uri", "RABBITMQ_URL":"rabbitmq_url",
             "MONGODB_DATABASE":"mongodb_database", "MONGODB_LINKS_COLLECTION":"mongodb_links_collection"}
    try:
        return Settings(**{field:source[key] for key,field in names.items() if key in source})
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors()})
        raise ConfigurationError("Invalid application configuration: " + ", ".join(fields)) from None
