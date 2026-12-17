"""Bounded async S3 reads; no bucket creation, CSV generation or worker completion."""
import asyncio
import hashlib
import re
from typing import Protocol
from uuid import UUID

from aiobotocore.session import get_session
from botocore.config import Config

MAX_REPORT_BYTES = 4 * 1024 * 1024
session = get_session()  # shared: a session per call reloads botocore models and blocks the loop


class StorageUnavailable(Exception):
    pass


class ReportStorage(Protocol):
    async def read(self, job: dict) -> bytes: ...


def expected_key(job_id):
    return f"reports/{job_id}.csv"


def validate_object(job):
    try:
        identifier = UUID(job["job_id"])
        if identifier.version != 4 or str(identifier) != job["job_id"]:
            raise StorageUnavailable()
    except (ValueError, TypeError, KeyError, AttributeError):
        raise StorageUnavailable() from None
    size = job.get("size_bytes")
    if (job.get("object_key") != expected_key(job["job_id"]) or job.get("content_type") != "text/csv"
            or type(size) is not int or not 1 <= size <= MAX_REPORT_BYTES
            or not isinstance(job.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", job["sha256"])):
        raise StorageUnavailable()


class S3ReportStorage:
    def __init__(self, settings):
        self.settings = settings

    async def read(self, job):
        validate_object(job)
        settings = self.settings
        if not all([settings.s3_endpoint, settings.s3_access_key_id, settings.s3_secret_access_key]):
            raise StorageUnavailable()
        try:
            async with asyncio.timeout(settings.storage_timeout):
                config = Config(connect_timeout=1, read_timeout=1, retries={"total_max_attempts": 1},
                                signature_version="s3v4", s3={"addressing_style": "path"}, proxies={})
                async with session.create_client("s3", endpoint_url=settings.s3_endpoint,
                        region_name=settings.s3_region, aws_access_key_id=settings.s3_access_key_id.get_secret_value(),
                        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(), config=config) as client:
                    result = await client.get_object(Bucket=settings.report_bucket, Key=expected_key(job["job_id"]))
                    async with result["Body"] as stream:
                        if (result["ContentLength"] != job["size_bytes"] or result.get("ContentType") != "text/csv"):
                            raise StorageUnavailable()
                        # Validate before HTTP headers: a broken/missing object must not become a partial 200.
                        chunks, size = [], 0
                        while chunk := await stream.read(65536):
                            size += len(chunk)
                            if size > job["size_bytes"]:
                                raise StorageUnavailable()
                            chunks.append(chunk)
                        body = b"".join(chunks)
                        if size != job["size_bytes"] or hashlib.sha256(body).hexdigest() != job["sha256"]:
                            raise StorageUnavailable()
                        return body
        except Exception:
            raise StorageUnavailable() from None
