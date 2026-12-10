"""API-side links access only. Replica deployment/schema administration belongs to B."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from pymongo import AsyncMongoClient, ReadPreference
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.write_concern import WriteConcern

class CodeCollision(Exception):
    pass

class RepositoryUnavailable(Exception):
    pass

@dataclass(frozen=True)
class Link:
    code: str
    original_url: str
    created_at: datetime

class LinkRepository(Protocol):
    async def insert(self, link: Link) -> None: ...
    async def get(self, code: str) -> Link | None: ...

class MongoLinkRepository:
    def __init__(self, settings):
        timeout = int(settings.database_timeout * 1000)
        self.timeout = settings.database_timeout
        self.client = AsyncMongoClient(settings.mongodb_uri.get_secret_value(), tz_aware=True,
            connectTimeoutMS=timeout, serverSelectionTimeoutMS=timeout, socketTimeoutMS=timeout,
            timeoutMS=timeout, retryWrites=False, retryReads=False, maxPoolSize=20)
        self.collection = self.client[settings.mongodb_database].get_collection(settings.mongodb_links_collection,
            write_concern=WriteConcern(w="majority", wtimeout=timeout), read_preference=ReadPreference.PRIMARY)

    async def insert(self, link: Link) -> None:
        try:
            async with asyncio.timeout(self.timeout):
                result = await self.collection.insert_one({"_id":link.code,"original_url":link.original_url,
                                                            "created_at":link.created_at})
                if not result.acknowledged:
                    raise RepositoryUnavailable()
        except DuplicateKeyError as error:
            if (error.details or {}).get("keyPattern") == {"_id":1}:
                raise CodeCollision() from None
            raise RepositoryUnavailable() from None
        except (PyMongoError, TimeoutError):
            raise RepositoryUnavailable() from None

    async def get(self, code: str) -> Link | None:
        try:
            async with asyncio.timeout(self.timeout):
                doc = await self.collection.find_one({"_id":code})
            if doc is None:
                return None
            return Link(doc["_id"], doc["original_url"], doc["created_at"].astimezone(timezone.utc))
        except (PyMongoError, TimeoutError, KeyError, TypeError, AttributeError):
            raise RepositoryUnavailable() from None

    async def close(self):
        await self.client.close()
