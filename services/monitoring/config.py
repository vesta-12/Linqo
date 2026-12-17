"""Settings read from environment variables."""
import os
from collections.abc import Mapping
from dataclasses import dataclass


class ConfigError(Exception):
    """Raised at start-up. The message names the variable, never its value."""


@dataclass(frozen=True)
class Settings:
    nginx_url: str
    api_1_url: str
    api_2_url: str
    worker_url: str
    function_url: str
    rabbitmq_url: str
    mongodb_monitor_uri: str
    s3_endpoint: str
    s3_access_key_id: str
    s3_secret_access_key: str
    report_bucket: str
    mongodb_database: str = "linqo"
    mongodb_members: tuple[str, ...] = ("mongo1:27017", "mongo2:27017", "mongo3:27017")
    s3_region: str = "us-east-1"
    poll_interval_seconds: float = 5.0
    probe_timeout_seconds: float = 1.0
    stale_after_seconds: float = 15.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] = os.environ) -> "Settings":
        def required(name: str) -> str:
            value = environ.get(name, "")
            if not value:
                raise ConfigError(f"missing environment variable {name}")
            return value

        def optional(name: str, default: str) -> str:
            return environ.get(name) or default

        def seconds(name: str, default: float) -> float:
            raw = environ.get(name)
            if not raw:
                return default
            try:
                value = float(raw)
            except ValueError:
                raise ConfigError(f"{name} must be a number") from None
            if value <= 0:
                raise ConfigError(f"{name} must be greater than zero")
            return value

        members = optional("MONGODB_MEMBERS", ",".join(cls.mongodb_members))
        return cls(
            nginx_url=required("NGINX_URL").rstrip("/"),
            api_1_url=required("API_1_URL").rstrip("/"),
            api_2_url=required("API_2_URL").rstrip("/"),
            worker_url=required("WORKER_URL").rstrip("/"),
            function_url=required("FUNCTION_URL").rstrip("/"),
            rabbitmq_url=required("RABBITMQ_URL"),
            mongodb_monitor_uri=required("MONGODB_MONITOR_URI"),
            s3_endpoint=required("S3_ENDPOINT"),
            s3_access_key_id=required("S3_ACCESS_KEY_ID"),
            s3_secret_access_key=required("S3_SECRET_ACCESS_KEY"),
            report_bucket=required("REPORT_BUCKET"),
            mongodb_database=optional("MONGODB_DATABASE", "linqo"),
            mongodb_members=tuple(part.strip() for part in members.split(",") if part.strip()),
            s3_region=optional("S3_REGION", "us-east-1"),
            poll_interval_seconds=seconds("POLL_INTERVAL_SECONDS", 5.0),
            probe_timeout_seconds=seconds("PROBE_TIMEOUT_SECONDS", 1.0),
            stale_after_seconds=seconds("STALE_AFTER_SECONDS", 15.0),
        )
