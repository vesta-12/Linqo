"""Link use cases; bounded collisions and one confirmed event per redirect attempt."""
import asyncio
from datetime import datetime, timezone
import secrets
import string
from uuid import uuid4

from .errors import ApiError
from .repository import Link, CodeCollision, RepositoryUnavailable
from .messaging import PublicationUnavailable
from .schemas import ClickEvent, ClickPayload

def generate_code():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(8))

def utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")

class LinkService:
    def __init__(self, settings, repository, publisher, generator=generate_code):
        self.settings, self.repository, self.publisher, self.generator = settings, repository, publisher, generator

    async def create(self, original_url):
        try:
            async with asyncio.timeout(self.settings.request_timeout):
                for _ in range(self.settings.collision_attempts):
                    now = datetime.now(timezone.utc)
                    # BSON Date persists milliseconds; return the same precision before/after storage.
                    created_at = now.replace(microsecond=(now.microsecond // 1000) * 1000)
                    link = Link(self.generator(), original_url, created_at)
                    try:
                        await self.repository.insert(link)
                        return link
                    except CodeCollision:
                        continue
                raise RepositoryUnavailable()
        except (RepositoryUnavailable, TimeoutError):
            raise ApiError(503,"DEPENDENCY_UNAVAILABLE","Link creation is temporarily unavailable.") from None

    async def get(self, code):
        try:
            async with asyncio.timeout(self.settings.database_timeout):
                link = await self.repository.get(code)
        except (RepositoryUnavailable, TimeoutError):
            raise ApiError(503,"DEPENDENCY_UNAVAILABLE","Link storage is temporarily unavailable.") from None
        if link is None:
            raise ApiError(404,"LINK_NOT_FOUND","The short link does not exist.")
        return link

    async def list(self, limit, cursor):
        from .pagination import decode_cursor, encode_cursor, Position
        from .schemas import LinkResponse
        from pydantic import ValidationError
        position = decode_cursor(cursor,'links')
        try:
            async with asyncio.timeout(self.settings.database_timeout):
                rows = await self.repository.list(limit,position)
            items = [LinkResponse.model_validate(self.response(row)) for row in rows[:limit]]
            more = len(rows)>limit
            next_cursor = encode_cursor(Position(rows[limit-1].created_at,rows[limit-1].code),'links') if more else None
            return {'items':items,'has_more':more,'next_cursor':next_cursor,'served_by':self.settings.instance_id}
        except (RepositoryUnavailable,TimeoutError,ValidationError,TypeError,ValueError,AttributeError):
            raise ApiError(503,'DEPENDENCY_UNAVAILABLE','Link listing is temporarily unavailable.') from None

    async def redirect(self, code):
        try:
            async with asyncio.timeout(self.settings.request_timeout):
                link = await self.get(code)
                timestamp = utc(datetime.now(timezone.utc))
                event = ClickEvent(event_id=str(uuid4()), occurred_at=timestamp, correlation_id=str(uuid4()),
                                   payload=ClickPayload(code=code, clicked_at=timestamp))
                async with asyncio.timeout(self.settings.publisher_timeout):
                    await self.publisher.publish(event)
                return link
        except (PublicationUnavailable, TimeoutError):
            raise ApiError(503,"DEPENDENCY_UNAVAILABLE","Click publication is unavailable or uncertain.") from None

    def response(self, link):
        return {"code":link.code,"original_url":link.original_url,
                "short_url":self.settings.public_base_url+"/r/"+link.code,
                "created_at":utc(link.created_at),"served_by":self.settings.instance_id}
