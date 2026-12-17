"""Bound request buffering to the agreed 8 KiB, before JSON parsing."""
import asyncio
from .errors import error_response

class RequestPolicyMiddleware:
    def __init__(self, app, instance_id, timeout=5):
        self.app, self.instance_id, self.timeout = app, instance_id, timeout

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope,receive,send)
            return
        started = False
        async def tracked_send(message):
            nonlocal started
            if message["type"] == "http.response.start": started = True
            await send(message)
        try:
            async with asyncio.timeout(self.timeout):
                await self.handle(scope,receive,tracked_send)
        except TimeoutError:
            if started: raise
            await error_response(self.instance_id,503,"DEPENDENCY_UNAVAILABLE","The request deadline was exceeded.")(scope,receive,send)

    async def handle(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope,receive,send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > 8192:
                await error_response(self.instance_id,422,"INVALID_REQUEST","Request body exceeds the allowed size.")(scope,receive,send)
                return
            body.extend(chunk)
            if not message.get("more_body",False):
                break
        replayed = False
        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()
        await self.app(scope,replay,send)
