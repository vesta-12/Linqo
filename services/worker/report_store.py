"""Majority-durable report lifecycle. No network side effects in transactions."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from bson.codec_options import CodecOptions
from pymongo import ReadPreference, ReturnDocument, timeout
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from .events import Conflict, InvalidEvent, digest, timestamp
from .report_events import validate_requested, validate_snapshot

class LeaseLost(RuntimeError):
    pass

class ReportFailure(RuntimeError):
    pass


def now():
    value = datetime.now(timezone.utc)
    return value.replace(microsecond=value.microsecond//1000*1000)


def utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')


class ReportStore:
    def __init__(self,client,database):
        self.client = client
        self.db = client.get_database(database, read_preference=ReadPreference.PRIMARY,
            read_concern=ReadConcern('majority'), write_concern=WriteConcern('majority',wtimeout=5000),codec_options=CodecOptions(tz_aware=True))
        self.jobs = self.db.report_jobs

    def binding(self,job,event):
        validate_requested(event)
        p = event['payload']
        if job is None or any(job.get(k)!=event['event_id'] for k in ('_id','job_id','idempotency_key')) or job.get('code')!=p['code'] or job.get('format')!='csv' or job.get('event')!=event or job.get('request_fingerprint')!=digest({'code':p['code'],'format':'csv'}) or job.get('requested_at')!=timestamp(p['requested_at']):
            raise Conflict('report binding mismatch')

    def claim(self,event):
        key = event['event_id']
        with timeout(10):
            job = self.jobs.find_one({'_id':key})
            self.binding(job,event)
            if job['status'] in ('completed','failed'):
                return 'terminal',job
            stamp = now()
            token = str(uuid4())
            claimed = self.jobs.find_one_and_update({'_id':key,'status':'pending'},
                {'$set':{'status':'processing','lease_token':token,'lease_expires_at':stamp+timedelta(seconds=60),'started_at':stamp,'updated_at':stamp},'$inc':{'claim_count':1}},return_document=ReturnDocument.AFTER)
            return ('claimed',claimed) if claimed else ('busy',None)

    def fence(self,key,token):
        return {'_id':key,'status':'processing','lease_token':token,'lease_expires_at':{'$gt':now()}}

    def renew(self,key,token):
        stamp = now()
        with timeout(10):
            result = self.jobs.update_one(self.fence(key,token),{'$set':{'lease_expires_at':stamp+timedelta(seconds=60),'updated_at':stamp}})
        if result.matched_count!=1:
            raise LeaseLost()

    def freeze(self,key,token):
        def transaction(session):
            job = self.jobs.find_one(self.fence(key,token),session=session)
            if job is None:
                raise LeaseLost()
            if 'snapshot' in job:
                snapshot = validate_snapshot(job['snapshot'])
                if digest(snapshot)!=job.get('snapshot_hash') or snapshot['code']!=job['code'] or timestamp(snapshot['snapshot_at'])!=job.get('snapshot_at'):
                    raise ReportFailure('inconsistent frozen snapshot')
                return snapshot,job['snapshot_hash']
            code = job['code']
            if self.db.links.find_one({'_id':code},session=session) is None:
                raise ReportFailure('unknown link')
            total = self.db.link_totals.find_one({'_id':code},session=session)
            rows = list(self.db.daily_counts.find({'code':code},{'_id':0,'date':1,'clicks':1},session=session).sort('date',1).limit(10001))
            stamp = now()
            snapshot = {'code':code,'snapshot_at':utc(stamp),'total_clicks':total['total_clicks'] if total else 0,'daily_clicks':rows}
            try:
                validate_snapshot(snapshot)
            except InvalidEvent:
                raise ReportFailure('invalid analytics snapshot') from None
            hashed = digest(snapshot)
            result = self.jobs.update_one(self.fence(key,token),{'$set':{'snapshot':snapshot,'snapshot_hash':hashed,'snapshot_at':stamp,'updated_at':stamp}},session=session)
            if result.matched_count!=1:
                raise LeaseLost()
            return snapshot,hashed
        with timeout(15), self.client.start_session() as session:
            return session.with_transaction(transaction,read_concern=ReadConcern('snapshot'),write_concern=WriteConcern('majority',wtimeout=5000),read_preference=ReadPreference.PRIMARY,max_commit_time_ms=5000)

    def record_attempt(self,key,token):
        with timeout(10):
            result = self.jobs.update_one(self.fence(key,token),{'$inc':{'processing_attempts':1},'$set':{'updated_at':now()}})
        if result.matched_count!=1:
            raise LeaseLost()

    def fail(self,key,token,code):
        if code not in ('REPORT_PROCESSING_FAILED','REPORT_RETRY_EXHAUSTED'):
            raise ValueError('unknown failure code')
        stamp = now()
        with timeout(10):
            result = self.jobs.update_one(self.fence(key,token),{'$set':{'status':'failed','failed_at':stamp,'updated_at':stamp,'error':{'code':code,'message':'Report processing failed.'}},'$unset':{'lease_token':'','lease_expires_at':''}})
        if result.matched_count!=1:
            raise LeaseLost()

    def complete(self,key,token,verified):
        # Caller must independently verify stored bytes before invoking this method.
        stamp = now()
        metadata = {k:verified[k] for k in ('object_key','content_type','size_bytes','sha256')}
        condition = self.fence(key,token)
        condition['snapshot_hash'] = verified['snapshot_hash']
        with timeout(10):
            result = self.jobs.update_one(condition,{'$set':{**metadata,'status':'completed','completed_at':stamp,'updated_at':stamp},'$unset':{'lease_token':'','lease_expires_at':''}})
        if result.matched_count!=1:
            raise LeaseLost()

    def recover_expired(self,limit=100):
        stamp = now()
        with timeout(10):
            rows = list(self.jobs.find({'status':'processing','lease_expires_at':{'$lte':stamp}},{'lease_token':1}).limit(limit))
            count = 0
            for row in rows:
                result = self.jobs.update_one({'_id':row['_id'],'status':'processing','lease_token':row['lease_token'],'lease_expires_at':{'$lte':stamp}}, {'$set':{'status':'pending','updated_at':stamp},'$unset':{'lease_token':'','lease_expires_at':'','republished_at':''},'$inc':{'lease_recoveries':1}})
                count += result.modified_count
            return count

    def pending_events(self,limit=100):
        with timeout(10):
            stamp = now()
            # The queued message is still there: republish a job at most every 5 minutes, not every cycle.
            query = {'status':'pending','requested_at':{'$lte':stamp-timedelta(seconds=30)},'$or':[{'republished_at':None},{'republished_at':{'$lte':stamp-timedelta(minutes=5)}}]}
            return [row['event'] for row in self.jobs.find(query,{'event':1}).sort('requested_at',1).limit(limit)]

    def mark_republished(self,key):
        with timeout(10):
            self.jobs.update_one({'_id':key,'status':'pending'},{'$set':{'republished_at':now()}})
