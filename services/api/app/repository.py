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
    async def list(self, limit: int, position) -> list[Link]: ...
    async def ready(self) -> bool: ...

class MongoLinkRepository:
    def __init__(self, settings):
        timeout = int(settings.database_timeout * 1000)
        self.timeout = settings.database_timeout
        self.instance_id = settings.instance_id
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

    async def list(self, limit, position):
        from .pagination import after_query
        try:
            async with asyncio.timeout(self.timeout):
                docs = await self.collection.find(after_query('created_at',position),collation={'locale':'simple'}).sort([('created_at',-1),('_id',-1)]).to_list(limit+1)
            return [Link(doc['_id'],doc['original_url'],doc['created_at'].astimezone(timezone.utc)) for doc in docs]
        except (PyMongoError, TimeoutError, KeyError, TypeError, AttributeError):
            raise RepositoryUnavailable() from None

    async def ready(self):
        async with asyncio.timeout(self.timeout):
            hello = await self.client.admin.command('hello')
            if not hello.get('isWritablePrimary') or not hello.get('setName'):
                return False
            probes = self.collection.database.get_collection('api_probes',write_concern=self.collection.write_concern)
            # A bounded, majority write to one fixed probe record, never business data.
            result = await probes.update_one({'_id':'api-core-'+self.instance_id}, {'$set':{'checked_at':datetime.now(timezone.utc)}}, upsert=True)
            return result.acknowledged and await probes.find_one({'_id':'api-core-'+self.instance_id}) is not None

    async def close(self):
        await self.client.close()
