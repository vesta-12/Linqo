"""API-owned readonly analytics and report acceptance; no aggregation or worker claims."""
import asyncio
from typing import Protocol

from pymongo import ReadPreference
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from .repository import RepositoryUnavailable


class BusinessRepository(Protocol):
    async def analytics(self, code: str) -> dict: ...
    async def list_jobs(self, limit: int, position, code: str | None) -> list[dict]: ...
    async def get_job(self, job_id: str) -> dict | None: ...
    async def reserve(self, document: dict) -> dict: ...
    async def mark_accepted(self, job_id: str, timestamp) -> None: ...


class MongoBusinessRepository:
    def __init__(self, settings, client):
        self.client = client
        self.timeout = settings.database_timeout
        self.database = client.get_database(settings.mongodb_database,
            read_preference=ReadPreference.PRIMARY, read_concern=ReadConcern("majority"),
            write_concern=WriteConcern(w="majority", wtimeout=int(self.timeout * 1000)))
        self.jobs = self.database.report_jobs

    async def analytics(self, code):
        try:
            async with asyncio.timeout(self.timeout):
                async with self.client.start_session() as session:
                    async with await session.start_transaction(read_concern=ReadConcern("snapshot"),
                            write_concern=self.database.write_concern, read_preference=ReadPreference.PRIMARY,
                            max_commit_time_ms=int(self.timeout * 1000)):
                        total = await self.database.link_totals.find_one({"_id": code}, session=session)
                        days = await self.database.daily_counts.find({"code": code}, session=session).sort("date", 1).to_list(10001)
                        return {"total_clicks": total["total_clicks"] if total else 0,
                                "daily_clicks": [{"date": row["date"], "clicks": row["clicks"]} for row in days],
                                "last_processed_at": total.get("last_processed_at") if total else None}
        except (PyMongoError, TimeoutError, KeyError, TypeError):
            raise RepositoryUnavailable() from None

    async def list_jobs(self, limit, position, code):
        from .pagination import after_query
        try:
            async with asyncio.timeout(self.timeout):
                return await self.jobs.find(after_query('requested_at',position,code),collation={'locale':'simple'}).sort([('requested_at',-1),('_id',-1)]).to_list(limit+1)
        except (PyMongoError, TimeoutError):
            raise RepositoryUnavailable() from None

    async def get_job(self, job_id):
        try:
            async with asyncio.timeout(self.timeout):
                return await self.jobs.find_one({"_id": job_id})
        except (PyMongoError, TimeoutError):
            raise RepositoryUnavailable() from None

    async def reserve(self, document):
        try:
            async with asyncio.timeout(self.timeout):
                # _id is both UUIDv4 job_id and the globally unique Idempotency-Key.
                result = await self.jobs.insert_one(document.copy())
                if not result.acknowledged:
                    raise RepositoryUnavailable()
                return document
        except DuplicateKeyError as error:
            if (error.details or {}).get("keyPattern") != {"_id": 1}:
                raise RepositoryUnavailable() from None
            existing = await self.get_job(document["_id"])
            if existing is None:
                raise RepositoryUnavailable()
            return existing
        except (PyMongoError, TimeoutError):
            raise RepositoryUnavailable() from None

    async def mark_accepted(self, job_id, timestamp):
        try:
            async with asyncio.timeout(self.timeout):
                result = await self.jobs.update_one({"_id": job_id, "accepted_at": None},
                                                     {"$set": {"accepted_at": timestamp}})
                if not result.acknowledged:
                    raise RepositoryUnavailable()
            if result.matched_count == 0:
                existing = await self.get_job(job_id)
                if existing is None or existing.get("accepted_at") is None:
                    raise RepositoryUnavailable()
        except (PyMongoError, TimeoutError):
            raise RepositoryUnavailable() from None
