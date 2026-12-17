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
    async def ready(self):
        if self.delay: await asyncio.sleep(self.delay)
        return not self.fail
    async def list(self, limit, position):
        if self.fail: raise RepositoryUnavailable()
        values=sorted(self.items.values(),key=lambda x:(x.created_at,x.code),reverse=True)
        return [x for x in values if position is None or (x.created_at,x.code)<(position.timestamp,position.identifier)][:limit+1]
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
        self.report_events=[]
        self.on_report=None
    async def ready(self):
        if self.delay: await asyncio.sleep(self.delay)
        return not self.fail
    async def publish_report(self,event):
        if self.delay: await asyncio.sleep(self.delay)
        if self.fail: raise PublicationUnavailable()
        self.report_events.append(event)
        if self.on_report: self.on_report(event)
    async def publish(self,event):
        if self.delay: await asyncio.sleep(self.delay)
        if self.fail: raise PublicationUnavailable()
        self.events.append(event)


class MemoryBusiness:
    """Explicit unit fixtures; database atomicity is verified separately against MongoDB."""
    def __init__(self):
        self.jobs = {}
        self.analytics_data = {}
        self.fail = False
        self.fail_acceptance = False

    async def list_jobs(self, limit, position, code):
        from copy import deepcopy
        if self.fail: raise RepositoryUnavailable()
        values=sorted(self.jobs.values(),key=lambda x:(x['requested_at'],x['_id']),reverse=True)
        return deepcopy([x for x in values if (code is None or x['code']==code) and (position is None or (x['requested_at'],x['_id'])<(position.timestamp,position.identifier))][:limit+1])
    async def analytics(self, code):
        if self.fail:
            raise RepositoryUnavailable()
        return self.analytics_data.get(code, {"total_clicks": 0, "daily_clicks": [], "last_processed_at": None})

    async def get_job(self, job_id):
        from copy import deepcopy
        if self.fail:
            raise RepositoryUnavailable()
        return deepcopy(self.jobs.get(job_id))

    async def reserve(self, document):
        from copy import deepcopy
        if self.fail:
            raise RepositoryUnavailable()
        self.jobs.setdefault(document["_id"], deepcopy(document))
        return deepcopy(self.jobs[document["_id"]])

    async def mark_accepted(self, job_id, timestamp):
        if self.fail or self.fail_acceptance:
            raise RepositoryUnavailable()
        if self.jobs[job_id]["accepted_at"] is None:
            self.jobs[job_id]["accepted_at"] = timestamp


class MemoryStorage:
    def __init__(self):
        self.objects = {}
        self.fail = False

    async def read(self, job):
        import hashlib
        from app.object_storage import StorageUnavailable, validate_object
        validate_object(job)
        body = self.objects.get(job["object_key"])
        if self.fail or body is None or len(body) != job["size_bytes"] or hashlib.sha256(body).hexdigest() != job["sha256"]:
            raise StorageUnavailable()
        return body


def create_test_app(settings=None, **kwargs):
    from app.main import create_app
    kwargs.setdefault("report_repository", MemoryBusiness())
    kwargs.setdefault("storage", MemoryStorage())
    return create_app(settings, **kwargs)
