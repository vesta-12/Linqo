"""Real MongoDB integration and contract checks; test data is isolated by random code."""
import os
import uuid
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pymongo import MongoClient
from worker.events import canonical, validate_click, InvalidEvent, Conflict
from worker.clicks import ClickStore

def event(code, stamp='2026-12-10T23:59:59Z'):
    return dict(schema_version='1.0',event_type='click.recorded',event_id=str(uuid.uuid4()),correlation_id=str(uuid.uuid4()),occurred_at=stamp,payload=dict(code=code,clicked_at=stamp))

def validate(e):
    return validate_click(canonical(e),message_id=e['event_id'],correlation_id=e['correlation_id'],content_type='application/json',delivery_mode=2,routing_key='click.recorded')

class ContractTests(unittest.TestCase):
    def test_valid(self):
        e=event('Ab3dE9xZ'); self.assertEqual(validate(e),e)
    def test_version(self):
        e=event('Ab3dE9xZ'); e['schema_version']='2.0'
        with self.assertRaises(InvalidEvent): validate(e)
    def test_invalid_calendar(self):
        with self.assertRaises(InvalidEvent): validate(event('Ab3dE9xZ','2026-02-30T00:00:00Z'))
    def test_extra(self):
        e=event('Ab3dE9xZ'); e['payload']['url']='bad'
        with self.assertRaises(InvalidEvent): validate(e)
    def test_mismatch(self):
        e=event('Ab3dE9xZ'); e['occurred_at']='2026-12-11T00:00:00Z'
        with self.assertRaises(InvalidEvent): validate(e)

class MongoTests(unittest.TestCase):
    def setUp(self):
        self.client=MongoClient(os.environ['MONGODB_WORKER_URI'],timeoutMS=15000)
        self.store=ClickStore(self.client,os.environ.get('MONGODB_DATABASE','linqo'))
        self.db=self.store.db
        self.code=uuid.uuid4().hex[:8]
        self.db.links.insert_one({'_id':self.code,'original_url':'https://example.org/','created_at':datetime.now(timezone.utc)})
        self.events=[]
    def tearDown(self):
        try:
            self.db.processed_clicks.delete_many({'_id':{'$in':self.events}})
            self.db.daily_counts.delete_many({'code':self.code})
            self.db.link_totals.delete_one({'_id':self.code})
            self.db.links.delete_one({'_id':self.code})
        finally: self.client.close()
    def make(self,stamp='2026-12-10T23:59:59Z'):
        e=event(self.code,stamp); self.events.append(e['event_id']); return e
    def test_sequential_and_utc(self):
        e=self.make(); self.assertEqual(self.store.process(e),'processed'); self.assertEqual(self.store.process(e),'duplicate')
        self.store.process(self.make('2026-12-11T00:00:00Z'))
        self.assertEqual(self.db.link_totals.find_one({'_id':self.code})['total_clicks'],2)
        self.assertEqual([(r['date'],r['clicks']) for r in self.db.daily_counts.find({'code':self.code}).sort('date',1)],[('2026-12-10',1),('2026-12-11',1)])
    def test_concurrent_duplicate(self):
        e=self.make()
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes=list(pool.map(self.store.process,[e]*4))
        self.assertEqual(outcomes.count('processed'),1)
        self.assertEqual(outcomes.count('duplicate'),3)
        self.assertEqual(self.db.link_totals.find_one({'_id':self.code})['total_clicks'],1)
    def test_conflict(self):
        e=self.make(); self.store.process(e); e['correlation_id']=str(uuid.uuid4())
        with self.assertRaises(Conflict): self.store.process(e)
        self.assertEqual(self.db.link_totals.find_one({'_id':self.code})['total_clicks'],1)
    def test_missing_link(self):
        e=self.make(); self.db.links.delete_one({'_id':self.code})
        with self.assertRaises(InvalidEvent): self.store.process(e)
        self.assertIsNone(self.db.processed_clicks.find_one({'_id':e['event_id']}))

if __name__=='__main__': unittest.main(verbosity=2)
