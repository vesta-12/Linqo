"""Explicit unit-test doubles only; never imported by production code."""
import asyncio
from app.repository import CodeCollision, RepositoryUnavailable
from app.messaging import PublicationUnavailable

class MemoryLinks:
    def __init__(self):
        self.items = {}
        self.fail = False
        self.delay = 0
        self.inserts = 0
    async def insert(self, link):
        self.inserts += 1
        if self.delay: await asyncio.sleep(self.delay)
        if self.fail: raise RepositoryUnavailable()
        if link.code in self.items: raise CodeCollision()
        self.items[link.code] = link
    async def get(self, code):
        if self.delay: await asyncio.sleep(self.delay)
        if self.fail: raise RepositoryUnavailable()
        return self.items.get(code)

class RecordingPublisher:
    def __init__(self):
        self.events=[]
        self.fail=False
        self.delay=0
    async def publish(self,event):
        if self.delay: await asyncio.sleep(self.delay)
        if self.fail: raise PublicationUnavailable()
        self.events.append(event)
