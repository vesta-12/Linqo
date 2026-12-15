"""Run against the local replica set; isolated UUID jobs and random link code."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4
from pymongo import MongoClient
from worker.events import Conflict, InvalidEvent, digest
from worker.report_events import validate_requested, validate_snapshot
from worker.report_store import ReportStore, LeaseLost, now, utc


def event(code):
    key = str(uuid4()); stamp = utc(now())
    return {'schema_version':'1.0','event_type':'report.requested','event_id':key,'correlation_id':str(uuid4()),'occurred_at':stamp,'payload':{'job_id':key,'code':code,'format':'csv','requested_at':stamp}}


class ContractTests(unittest.TestCase):
    def test_identity(self):
        e=event('Ab3dE9xZ'); self.assertEqual(validate_requested(e),e)
        e['payload']['job_id']=str(uuid4())
        with self.assertRaises(InvalidEvent): validate_requested(e)

    def test_snapshot_sum(self):
        s={'code':'Ab3dE9xZ','snapshot_at':utc(now()),'total_clicks':2,'daily_clicks':[{'date':'2026-12-10','clicks':1}]}
        with self.assertRaises(InvalidEvent): validate_snapshot(s)

    def test_snapshot_duplicate_dates(self):
        s={'code':'Ab3dE9xZ','snapshot_at':utc(now()),'total_clicks':2,'daily_clicks':[{'date':'2026-12-10','clicks':1}]*2}
        with self.assertRaises(InvalidEvent): validate_snapshot(s)


class MongoTests(unittest.TestCase):
    def setUp(self):
        self.client=MongoClient(os.environ['MONGODB_WORKER_URI'],timeoutMS=15000)
        self.store=ReportStore(self.client,os.environ['MONGODB_DATABASE'])
        self.db=self.store.db; self.code=uuid4().hex[:8]; self.e=event(self.code); self.key=self.e['event_id']
        self.db.links.insert_one({'_id':self.code,'original_url':'https://example.com','created_at':now()})
        self.addCleanup(self.client.close)
        self.addCleanup(self.cleanup)
        self.db.link_totals.insert_one({'_id':self.code,'total_clicks':2})
        self.db.daily_counts.insert_one({'code':self.code,'date':'2026-12-10','clicks':2})
        from worker.events import timestamp
        stamp=timestamp(self.e['occurred_at'])
        self.db.report_jobs.insert_one({'_id':self.key,'job_id':self.key,'idempotency_key':self.key,'code':self.code,'format':'csv','request_fingerprint':digest({'code':self.code,'format':'csv'}),'event':self.e,'status':'pending','requested_at':stamp,'updated_at':stamp,'accepted_at':None})

    def cleanup(self):
        self.db.report_jobs.delete_one({'_id':self.key}); self.db.daily_counts.delete_many({'code':self.code}); self.db.link_totals.delete_one({'_id':self.code}); self.db.links.delete_one({'_id':self.code})

    def claim(self):
        status,job=self.store.claim(self.e); self.assertEqual(status,'claimed'); return job['lease_token']

    def test_concurrent_claim(self):
        with ThreadPoolExecutor(4) as pool:
            statuses=list(pool.map(lambda _: self.store.claim(self.e)[0],range(4)))
        self.assertEqual(statuses.count('claimed'),1); self.assertEqual(statuses.count('busy'),3)

    def test_conflict(self):
        e={**self.e,'correlation_id':str(uuid4())}
        with self.assertRaises(Conflict): self.store.claim(e)

    def test_frozen_recovery(self):
        token=self.claim(); s,h=self.store.freeze(self.key,token)
        self.db.link_totals.update_one({'_id':self.code},{'$inc':{'total_clicks':1}})
        self.db.daily_counts.update_one({'code':self.code},{'$inc':{'clicks':1}})
        self.db.report_jobs.update_one({'_id':self.key},{'$set':{'lease_expires_at':now()-timedelta(seconds=1)}})
        self.assertGreaterEqual(self.store.recover_expired(),1)
        newer=self.claim(); self.assertNotEqual(token,newer)
        with self.assertRaises(LeaseLost): self.store.renew(self.key,token)
        with self.assertRaises(LeaseLost): self.store.fail(self.key,token,'REPORT_PROCESSING_FAILED')
        self.assertEqual(self.store.freeze(self.key,newer),(s,h))
        self.assertEqual(s['total_clicks'],2)

    def test_terminal_noop(self):
        token=self.claim(); self.store.record_attempt(self.key,token); self.store.fail(self.key,token,'REPORT_RETRY_EXHAUSTED')
        state,job=self.store.claim(self.e); self.assertEqual(state,'terminal'); self.assertEqual(job['processing_attempts'],1); self.assertEqual(job['status'],'failed')

    def test_renew(self):
        token=self.claim(); self.store.renew(self.key,token)
        self.assertEqual(self.db.report_jobs.find_one({'_id':self.key})['lease_token'],token)

    def test_reconcile_original(self):
        # Preserve the actual original timestamp and event across reconciliation.
        stamp=now()-timedelta(seconds=31)
        self.e['occurred_at']=self.e['payload']['requested_at']=utc(stamp)
        self.db.report_jobs.update_one({'_id':self.key},{'$set':{'requested_at':stamp,'event':self.e}})
        self.assertIn(self.e,self.store.pending_events())

    def test_republish_throttle(self):
        stamp=now()-timedelta(seconds=31)
        self.db.report_jobs.update_one({'_id':self.key},{'$set':{'requested_at':stamp}})
        self.assertIn(self.e,self.store.pending_events())
        self.store.mark_republished(self.key)
        self.assertNotIn(self.e,self.store.pending_events())
        self.db.report_jobs.update_one({'_id':self.key},{'$set':{'republished_at':now()-timedelta(minutes=6)}})
        self.assertIn(self.e,self.store.pending_events())

    def test_recovery_clears_republished(self):
        self.store.mark_republished(self.key)
        token=self.claim()
        self.db.report_jobs.update_one({'_id':self.key},{'$set':{'lease_expires_at':now()-timedelta(seconds=1),'requested_at':now()-timedelta(seconds=31)}})
        self.assertGreaterEqual(self.store.recover_expired(),1)
        self.assertNotIn('republished_at',self.db.report_jobs.find_one({'_id':self.key}))
        self.assertIn(self.e,self.store.pending_events())

    def test_mark_republished_only_pending(self):
        token=self.claim(); self.store.mark_republished(self.key)
        self.assertNotIn('republished_at',self.db.report_jobs.find_one({'_id':self.key}))

if __name__=='__main__': unittest.main(verbosity=2)
