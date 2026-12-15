"""API analytics reads, durable acceptance and downloads; lifecycle progress belongs to B."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError
from .errors import ApiError
from .links import utc
from .messaging import PublicationUnavailable
from .object_storage import StorageUnavailable, expected_key, validate_object
from .report_schemas import Analytics, ReportRequested, ReportPayload, ReportJob
from .repository import RepositoryUnavailable

JOB_ADAPTER = TypeAdapter(ReportJob)


def now_ms():
    now = datetime.now(timezone.utc)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def fingerprint(code, format):
    canonical = json.dumps({"code": code, "format": format}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


class ReportService:
    def __init__(self, settings, links, repository, publisher, storage):
        self.settings, self.links, self.repository = settings, links, repository
        self.publisher, self.storage = publisher, storage

    async def analytics(self, code):
        await self.links.get(code)
        try:
            async with asyncio.timeout(self.settings.database_timeout):
                data = await self.repository.analytics(code)
            last = data["last_processed_at"]
            return Analytics(code=code, total_clicks=data["total_clicks"], daily_clicks=data["daily_clicks"],
                last_processed_at=utc(last) if last is not None else None,
                as_of=utc(datetime.now(timezone.utc)), served_by=self.settings.instance_id)
        except (RepositoryUnavailable, TimeoutError, ValidationError, KeyError, TypeError, AttributeError):
            raise self.unavailable() from None

    def unavailable(self):
        return ApiError(503, "DEPENDENCY_UNAVAILABLE", "Report or analytics dependencies are unavailable or uncertain.")

    def receipt(self, job):
        return {"job_id": job["job_id"], "code": job["code"],
                "status_url": self.settings.public_base_url + "/api/v1/reports/" + job["job_id"],
                "served_by": self.settings.instance_id}

    def validate_binding(self, job, key, code, format):
        if job["request_fingerprint"] != fingerprint(code, format):
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "The key is already bound to another report request.")
        event = ReportRequested.model_validate(job["event"])
        if (job["_id"] != key or job["job_id"] != key or job["idempotency_key"] != key
                or job["code"] != code or job["format"] != format or event.event_id != key
                or event.payload.code != code or event.payload.format != format
                or event.payload.requested_at != utc(job["requested_at"])):
            raise RepositoryUnavailable()
        return event

    async def create(self, code, format, key):
        try:
            async with asyncio.timeout(self.settings.request_timeout):
                job = await self.repository.get_job(key)
                if job is None:
                    await self.links.get(code)
                    requested = now_ms()
                    event = ReportRequested(event_id=key, occurred_at=utc(requested), correlation_id=str(uuid4()),
                        payload=ReportPayload(job_id=key, code=code, format=format, requested_at=utc(requested)))
                    job = await self.repository.reserve({"_id": key, "job_id": key, "idempotency_key": key,
                        "code": code, "format": format, "request_fingerprint": fingerprint(code, format),
                        "status": "pending", "requested_at": requested, "updated_at": requested,
                        "event": event.model_dump(), "accepted_at": None})
                event = self.validate_binding(job, key, code, format)
                if job.get("accepted_at") is None:
                    # Concurrent first requests may publish duplicates with identical original envelopes.
                    await self.publisher.publish_report(event)
                    # Never write status/updated_at: the Worker may already have advanced the job.
                    await self.repository.mark_accepted(key, now_ms())
                return self.receipt(job)
        except (RepositoryUnavailable, PublicationUnavailable, TimeoutError, ValidationError, KeyError, TypeError, AttributeError):
            raise self.unavailable() from None

    async def get(self, job_id):
        try:
            async with asyncio.timeout(self.settings.database_timeout):
                job = await self.repository.get_job(job_id)
            if job is None:
                raise ApiError(404, "REPORT_NOT_FOUND", "The report job does not exist.")
            if job["job_id"] != job_id or job["_id"] != job_id:
                raise RepositoryUnavailable()
            return job
        except (RepositoryUnavailable, TimeoutError, KeyError, TypeError):
            raise self.unavailable() from None

    async def status(self, job_id):
        return self.serialize_status(await self.get(job_id))

    def serialize_status(self, job):
        try:
            job_id = job['job_id']
            if job['_id'] != job_id:
                raise ValueError('Inconsistent report identity')
            body = {"job_id": job_id, "code": job["code"], "status": job["status"],
                "requested_at": utc(job["requested_at"]), "updated_at": utc(job["updated_at"]),
                "served_by": self.settings.instance_id}
            if job["status"] == "processing":
                body["started_at"] = utc(job["started_at"])
            elif job["status"] == "completed":
                validate_object(job)
                body.update(completed_at=utc(job["completed_at"]), snapshot_at=utc(job["snapshot_at"]),
                            object_key=expected_key(job_id), download_url=self.receipt(job)["status_url"] + "/download")
            elif job["status"] == "failed":
                body["failed_at"] = utc(job["failed_at"])
                body["error"] = {"code": job["error"]["code"], "message": "Report processing failed."}
            return JOB_ADAPTER.validate_python(body)
        except (ValidationError, KeyError, TypeError, AttributeError, StorageUnavailable, ValueError):
            raise self.unavailable() from None

    async def list(self, limit, cursor, code):
        from .pagination import decode_cursor, encode_cursor, Position
        position = decode_cursor(cursor,'reports',code)
        try:
            async with asyncio.timeout(self.settings.database_timeout):
                rows = await self.repository.list_jobs(limit,position,code)
            items = [self.serialize_status(row) for row in rows[:limit]]
            more = len(rows)>limit
            next_cursor = encode_cursor(Position(rows[limit-1]['requested_at'],rows[limit-1]['job_id']),'reports',code) if more else None
            return {'items':items,'has_more':more,'next_cursor':next_cursor,'served_by':self.settings.instance_id}
        except (RepositoryUnavailable,TimeoutError,KeyError,TypeError,ValueError):
            raise self.unavailable() from None

    async def download(self, job_id):
        job = await self.get(job_id)
        state = job.get("status")
        if not isinstance(state, str):
            raise self.unavailable()
        if state == "failed":
            raise ApiError(409, "REPORT_FAILED", "Report processing failed.")
        if state in {"pending", "processing"}:
            raise ApiError(409, "REPORT_NOT_READY", "The report is not completed.")
        if state != "completed":
            raise self.unavailable()
        try:
            validate_object(job)
            async with asyncio.timeout(self.settings.storage_timeout):
                return await self.storage.read(job)
        except (StorageUnavailable, TimeoutError, KeyError, TypeError):
            raise self.unavailable() from None
