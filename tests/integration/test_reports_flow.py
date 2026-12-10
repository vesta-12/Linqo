"""Real report APIs with explicit seeded analytics/completion; no fake Worker/function."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import time
from uuid import uuid4

import httpx2 as httpx
import pytest

from app.reports import now_ms
from test_url_flow import create, validate

pytestmark = pytest.mark.integration


def request_report(stack, code, key):
    response = stack.request('POST',f'/api/v1/links/{code}/reports',json={'format':'csv'},
                             headers={'Idempotency-Key':key})
    if response.status_code == 202:
        validate('report_accepted',response.json())
    return response


def consume_report(stack):
    connection = stack.rabbit()
    try:
        channel = connection.channel()
        method, properties, raw = channel.basic_get('linqo.reports.v1',auto_ack=False)
        if method is None:
            return None
        event = json.loads(raw)
        validate('report_requested',event)
        assert event['event_id'] == event['payload']['job_id']
        assert event['occurred_at'] == event['payload']['requested_at']
        assert properties.message_id == event['event_id'] and properties.correlation_id == event['correlation_id']
        assert properties.delivery_mode == 2 and properties.content_type == 'application/json'
        channel.basic_ack(method.delivery_tag)
        stack.evidence['observations'].setdefault('report_events',[]).append(event)
        return event
    finally:
        connection.close()


def get_job(stack, key):
    async def read(db): return await db.report_jobs.find_one({'_id':key})
    return stack.database(read)


def seed_completed(stack, job_id, code):
    """A controlled completed-job/object fixture, explicitly not actual function output."""
    timestamp = now_ms()
    body = (f'job_id,code,snapshot_at,date,clicks,total_clicks\n'
            f'{job_id},{code},2026-12-10T00:00:00Z,2026-12-09,2,5\n'
            f'{job_id},{code},2026-12-10T00:00:00Z,2026-12-10,3,5\n').encode()
    key = f'reports/{job_id}.csv'
    checksum = hashlib.sha256(body).hexdigest()
    snapshot = {'code':code,'snapshot_at':'2026-12-10T00:00:00Z','total_clicks':5,
                'daily_clicks':[{'date':'2026-12-09','clicks':2},{'date':'2026-12-10','clicks':3}]}
    snapshot_hash = hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    async def seed_object(client):
        try:
            await client.create_bucket(Bucket='linqo-reports')
        except client.exceptions.BucketAlreadyOwnedByYou:
            pass
        await client.put_object(Bucket='linqo-reports',Key=key,Body=body,ContentType='text/csv')
    stack.s3(seed_object)
    async def seed_job(db):
        await db.report_jobs.update_one({'_id':job_id},{'$set':{'status':'completed','updated_at':timestamp,
            'completed_at':timestamp,'snapshot_at':datetime(2026,12,10,tzinfo=timezone.utc),
            'object_key':key,'content_type':'text/csv','size_bytes':len(body),'sha256':checksum,
            'snapshot':snapshot,'snapshot_hash':snapshot_hash}})
    stack.database(seed_job)
    stack.evidence['observations'].setdefault('seeded_completion_fixtures',[]).append({
        'job_id':job_id,'object_key':key,'sha256':checksum,'body':body.decode(),
        'origin':'TEST-SEEDED object and completed job; no Worker or Serverless Function executed'})
    return body


def test_report_api_demonstration_with_explicit_seeded_data(stack):
    code = create(stack)['code']
    path = f'/api/v1/links/{code}/analytics'
    zero = stack.request('GET',path)
    assert zero.status_code == 200 and zero.json()['total_clicks'] == 0
    assert zero.json()['daily_clicks'] == [] and zero.json()['last_processed_at'] is None
    async def seed(db):
        await db.link_totals.insert_one({'_id':code,'total_clicks':5,
            'last_processed_at':datetime(2026,12,10,0,0,1,tzinfo=timezone.utc)})
        await db.daily_counts.insert_many([{'code':code,'date':'2026-12-09','clicks':2},
                                          {'code':code,'date':'2026-12-10','clicks':3}])
    stack.database(seed)
    stack.evidence['observations']['seeded_analytics'] = {'code':code,'total_clicks':5,
        'daily_clicks':[{'date':'2026-12-09','clicks':2},{'date':'2026-12-10','clicks':3}],
        'origin':'TEST-SEEDED processed analytics; no aggregation Worker executed'}
    processed = stack.request('GET',path)
    assert processed.status_code == 200 and processed.json()['total_clicks'] == 5
    validate('analytics',processed.json())
    key = str(uuid4())
    response = request_report(stack,code,key)
    assert response.status_code == 202 and response.json()['job_id'] == key
    event = consume_report(stack)
    assert event['payload']['job_id'] == key and event['payload']['code'] == code
    persisted = get_job(stack,key)
    assert persisted['accepted_at'] is not None and persisted['event'] == event
    status = stack.request('GET','/api/v1/reports/'+key)
    assert status.status_code == 200 and status.json()['status'] == 'pending'
    validate('report_job',status.json())
    assert request_report(stack,code,key).json()['job_id'] == key
    assert consume_report(stack) is None
    stack.dc('restart','api-1','api-2',timeout=60)
    stack.wait_api()
    assert stack.request('GET','/api/v1/reports/'+key).json()['job_id'] == key
    expected = seed_completed(stack,key,code)
    completed = stack.request('GET','/api/v1/reports/'+key)
    validate('report_job',completed.json())
    download = stack.request('GET',f'/api/v1/reports/{key}/download')
    assert download.status_code == 200 and download.content == expected
    assert download.headers['content-type'].startswith('text/csv')
    assert download.headers['content-disposition'] == f'attachment; filename="linqo-report-{key}.csv"'
    identities = {stack.request('GET',path).json()['served_by'] for _ in range(10)}
    assert identities == {'api-1','api-2'}
    stack.evidence['observations']['report_demo'] = {'job_id':key,'code':code,
        'download_sha256':hashlib.sha256(download.content).hexdigest(),'identities':sorted(identities)}


def test_atomic_idempotency_across_both_real_api_instances(stack):
    code = create(stack)['code']
    key = str(uuid4())
    ports = [stack.host_port(name,8000) for name in ['api-1','api-2']]
    def submit(number):
        with httpx.Client(trust_env=False,timeout=10) as client:
            response = client.post(f'http://127.0.0.1:{ports[number%2]}/api/v1/links/{code}/reports',
                json={'format':'csv'},headers={'Idempotency-Key':key})
            return response.status_code,response.json()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit,range(16)))
    assert all(status == 202 for status,_ in results),results
    assert {body['job_id'] for _,body in results} == {key}
    assert {body['served_by'] for _,body in results} == {'api-1','api-2'}
    async def count(db): return await db.report_jobs.count_documents({'idempotency_key':key})
    assert stack.database(count) == 1
    original = get_job(stack,key)['event']
    messages = []
    while event := consume_report(stack): messages.append(event)
    assert messages and all(event == original for event in messages)
    other = create(stack)['code']
    assert request_report(stack,other,key).status_code == 409
    stack.evidence['observations']['concurrent_idempotency'] = {'requests':16,'logical_jobs':1,
        'event_copies':len(messages),'identical_envelopes':True,'both_api_instances':True}


def test_real_failed_publication_recovers_original_report_job(stack):
    code = create(stack)['code']
    key = str(uuid4())
    connection = stack.rabbit()
    channel = connection.channel()
    channel.queue_unbind('linqo.reports.v1','linqo.events.v1','report.requested')
    try:
        assert request_report(stack,code,key).status_code == 503
        job = get_job(stack,key)
        assert job['status'] == 'pending' and job['accepted_at'] is None
        original = job['event']
    finally:
        channel.queue_bind('linqo.reports.v1','linqo.events.v1','report.requested')
        connection.close()
    # Seed an advanced, still-unaccepted job to exercise the cross-system recovery window.
    async def advance(db):
        await db.report_jobs.update_one({'_id':key},{'$set':{'status':'processing','started_at':now_ms()}})
    stack.database(advance)
    assert request_report(stack,code,key).status_code == 202
    assert consume_report(stack) == original
    assert get_job(stack,key)['event'] == original
    assert request_report(stack,code,key).status_code == 202
    assert get_job(stack,key)['status'] == 'processing'
    assert consume_report(stack) is None
    stack.evidence['observations']['recoverable_report'] = {'job_id':key,'original_event_reused':True,
        'advanced_state_fixture':'processing','state_preserved':True}


def test_real_report_broker_unavailable_and_accepted_replay(stack):
    code = create(stack)['code']
    accepted = str(uuid4())
    assert request_report(stack,code,accepted).status_code == 202
    consume_report(stack)
    key = str(uuid4())
    stack.dc('stop','--timeout','10','rabbitmq')
    try:
        assert request_report(stack,code,key).status_code == 503
        original = get_job(stack,key)['event']
        assert request_report(stack,code,accepted).status_code == 202
    finally:
        stack.recover('rabbitmq')
    assert request_report(stack,code,key).status_code == 202
    assert consume_report(stack) == original


def test_real_download_missing_object_and_storage_recovery(stack):
    code = create(stack)['code']
    key = str(uuid4())
    assert request_report(stack,code,key).status_code == 202
    consume_report(stack)
    expected = seed_completed(stack,key,code)
    async def remove(client): await client.delete_object(Bucket='linqo-reports',Key=f'reports/{key}.csv')
    stack.s3(remove)
    assert stack.request('GET',f'/api/v1/reports/{key}/download').status_code == 503
    seed_completed(stack,key,code)
    stack.dc('stop','--timeout','10','minio-test')
    try:
        response = stack.request('GET',f'/api/v1/reports/{key}/download')
        assert response.status_code == 503 and 'content-disposition' not in response.headers
    finally:
        stack.recover('minio-test')
    assert stack.request('GET',f'/api/v1/reports/{key}/download').content == expected


def test_json_contract_errors_through_real_nginx(stack):
    code = create(stack)['code']
    for path,field in [('/api/v1/links','original_url'),(f'/api/v1/links/{code}/reports','format')]:
        for body,media,status,error in [(b'\xff','application/json',400,'MALFORMED_JSON'),
            (('{"'+field+'":NaN}').encode(),'application/json',400,'MALFORMED_JSON'),
            (b'{}','application/vnd.example+json',422,'INVALID_REQUEST')]:
            response = stack.request('POST',path,content=body,
                headers={'Content-Type':media,'Idempotency-Key':str(uuid4())})
            assert response.status_code == status
            validate('error',response.json())
            assert response.json()['error']['code'] == error
            assert response.headers['x-served-by'] == response.json()['served_by']
