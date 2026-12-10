"""Live HTTP invocation + independent read-only S3 verification."""
import asyncio
import copy
import hashlib
import json
import os
import unittest
import urllib.request
import urllib.error
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from aiobotocore.session import get_session
from botocore.config import Config
from worker.events import digest
from report_generator.handler import parse, render


def event(total=11):
    job=str(uuid4()); stamp='2026-12-10T21:00:00Z'
    snapshot={'code':'LWTh2Sdx','snapshot_at':stamp,'total_clicks':total,'daily_clicks':[{'date':'2026-12-10','clicks':total}] if total else []}
    return {'schema_version':'1.0','event_type':'report.generate','event_id':job,'correlation_id':str(uuid4()),'occurred_at':stamp,'payload':{'job_id':job,'format':'csv','snapshot':snapshot,'snapshot_hash':digest(snapshot)}}


def invoke(e):
    req=urllib.request.Request('http://report-generator:8080/invoke',data=json.dumps(e).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=20) as r: return r.status,json.load(r)
    except urllib.error.HTTPError as r: return r.code,json.load(r)


async def read(key):
    e=os.environ
    async with get_session().create_client('s3',endpoint_url=e['S3_ENDPOINT'],region_name=e['S3_REGION'],aws_access_key_id=e['S3_ACCESS_KEY_ID'],aws_secret_access_key=e['S3_SECRET_ACCESS_KEY'],config=Config(connect_timeout=2,read_timeout=3,retries={'total_max_attempts':1},s3={'addressing_style':'path'})) as s3:
        r=await s3.get_object(Bucket=e['REPORT_BUCKET'],Key=key)
        async with r['Body'] as body: data=await body.read()
        return data,r['ContentType'],r['Metadata']


class GeneratorTests(unittest.TestCase):
    def test_render_zero(self):
        e=event(0); data,_=render(parse(json.dumps(e).encode()))
        self.assertEqual(data.decode().splitlines()[1],f"{e['event_id']},LWTh2Sdx,2026-12-10T21:00:00Z,,0,0")

    def test_live_invalid_hash(self):
        e=event(); e['payload']['snapshot_hash']='0'*64
        status,result=invoke(e)
        self.assertEqual(status,422); self.assertFalse(result['error']['retryable'])

    def test_live_repeat_and_checksum(self):
        e=event(); status,result=invoke(e)
        self.assertEqual(status,200)
        self.assertEqual(result['object_key'],f"reports/{e['event_id']}.csv")
        data,ctype,metadata=asyncio.run(read(result['object_key']))
        expected=(f"job_id,code,snapshot_at,date,clicks,total_clicks\n{e['event_id']},LWTh2Sdx,2026-12-10T21:00:00Z,2026-12-10,11,11\n").encode()
        self.assertEqual(data,expected); self.assertEqual(ctype,'text/csv')
        self.assertEqual(len(data),result['size_bytes']); self.assertEqual(hashlib.sha256(data).hexdigest(),result['sha256'])
        self.assertEqual(metadata['snapshot_hash'],e['payload']['snapshot_hash'])
        self.assertEqual(invoke(e),(200,result)); self.assertEqual(asyncio.run(read(result['object_key']))[0],data)
        print('Persisted test object:',result['object_key'])


    def test_live_conflicting_snapshot(self):
        e=event(); status,result=invoke(e)
        self.assertEqual(status,200)
        original=asyncio.run(read(result['object_key']))
        conflict=copy.deepcopy(e)
        snapshot=conflict['payload']['snapshot']
        snapshot['total_clicks']=12
        snapshot['daily_clicks'][0]['clicks']=12
        conflict['payload']['snapshot_hash']=digest(snapshot)
        status,failed=invoke(conflict)
        self.assertEqual(status,422)
        self.assertFalse(failed['error']['retryable'])
        self.assertEqual(asyncio.run(read(result['object_key'])),original)
        self.assertEqual(invoke(e),(200,result))

    def test_live_concurrent_conflict(self):
        e=event(); other=copy.deepcopy(e)
        snapshot=other['payload']['snapshot']
        snapshot['total_clicks']=12
        snapshot['daily_clicks'][0]['clicks']=12
        other['payload']['snapshot_hash']=digest(snapshot)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(invoke,[e,other]))
        # A concurrent conditional PUT can return 409 (mapped to 503); retry
        # the exact same invocation to establish its final outcome.
        results=[invoke(candidate) if result[0]==503 else result
                 for candidate,result in zip([e,other],results)]
        self.assertEqual(sorted(r[0] for r in results),[200,422])
        winner=[r[1] for r in results if r[0]==200][0]
        data,_,metadata=asyncio.run(read(winner['object_key']))
        self.assertEqual(hashlib.sha256(data).hexdigest(),winner['sha256'])
        self.assertEqual(metadata['snapshot_hash'],winner['snapshot_hash'])
        self.assertEqual(len(data),winner['size_bytes'])


if __name__=='__main__': unittest.main(verbosity=2)
