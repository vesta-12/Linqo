"""Validated process configuration, with no implicit .env loading or business settings."""
from collections.abc import Mapping
from typing import Literal
import os

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ConfigurationError(ValueError):
    """A configuration error whose message never includes the supplied values."""


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instance_id: str = Field(default="api-local", pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    environment: Literal["local", "test", "production"] = "local"


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if environ is None else environ
    try:
        return Settings(instance_id=source.get("LINQO_INSTANCE_ID", "api-local"),
                        environment=source.get("LINQO_ENVIRONMENT", "local"))
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors()})
        raise ConfigurationError("Invalid application configuration: " + ", ".join(fields)) from None
