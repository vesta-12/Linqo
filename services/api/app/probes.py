"""API-owned bounded core probes; independent system monitoring belongs to Student C."""
import asyncio
from datetime import datetime, timezone
from .links import utc


class ProbeService:
    def __init__(self, settings, repository, publisher):
        self.settings,self.repository,self.publisher = settings,repository,publisher

    async def readiness(self):
        async def observe(name, call, timeout):
            try:
                async with asyncio.timeout(timeout):
                    result = await call()
                up = result is True
            except Exception:
                up = False
            return name, {'status':'up' if up else 'down','checked_at':utc(datetime.now(timezone.utc))}
        results = await asyncio.gather(observe('mongodb',self.repository.ready,self.settings.database_timeout),
                                       observe('rabbitmq',self.publisher.ready,self.settings.publisher_timeout))
        dependencies = dict(results)
        ready = all(item['status']=='up' for item in dependencies.values())
        return {'status':'ready' if ready else 'not_ready','dependencies':dependencies,'served_by':self.settings.instance_id}
