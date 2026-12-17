"""Contract, failure-window and replay tests with explicitly injected unit fixtures."""
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi.testclient import TestClient
import jsonschema
from pamqp.commands import Basic
import pytest

from app.config import Settings
from app.links import LinkService
from app.messaging import RabbitClickPublisher, PublicationUnavailable
from app.object_storage import S3ReportStorage, StorageUnavailable
from app.report_schemas import ReportRequested, ReportPayload
from app.reports import ReportService, now_ms
from app.repository import Link
from fakes import MemoryLinks, RecordingPublisher, MemoryBusiness, MemoryStorage, create_test_app

SCHEMAS = Path(__file__).resolve().parents[1] / 'contracts'
CODE = 'Ab3dE9xZ'


def validate(name, value):
    jsonschema.validate(value, json.loads((SCHEMAS / (name + '.json')).read_text()),
                        format_checker=jsonschema.FormatChecker())


@pytest.fixture
def reports():
    links, publisher, data, storage = MemoryLinks(), RecordingPublisher(), MemoryBusiness(), MemoryStorage()
    links.items[CODE] = Link(CODE, 'https://example.org', now_ms())
    app = create_test_app(Settings(instance_id='api-report-test'), repository=links,
                         publisher=publisher, report_repository=data, storage=storage)
    with TestClient(app) as client:
        yield client, data, publisher, storage, links


def submit(client, key=None, code=CODE, body=None):
    return client.post(f'/api/v1/links/{code}/reports', json=body or {'format':'csv'},
                       headers={'Idempotency-Key':key or str(uuid4())})


def complete(data, storage, job_id):
    job = data.jobs[job_id]
    timestamp = now_ms()
    body = (f'job_id,code,snapshot_at,date,clicks,total_clicks\n'
            f'{job_id},{CODE},2026-12-10T00:00:00Z,2026-12-10,2,2\n').encode()
    job.update(status='completed', updated_at=timestamp, completed_at=timestamp,
               snapshot_at=timestamp, object_key=f'reports/{job_id}.csv', content_type='text/csv',
               size_bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    storage.objects[job['object_key']] = body
    return body


def test_zero_analytics_and_seeded_utc_boundary_snapshot(reports):
    client, data, _, _, _ = reports
    first = client.get(f'/api/v1/links/{CODE}/analytics')
    assert first.status_code == 200
    validate('analytics', first.json())
    assert first.json()['total_clicks'] == 0 and first.json()['daily_clicks'] == []
    assert first.json()['last_processed_at'] is None
    data.analytics_data[CODE] = {'total_clicks':5,'daily_clicks':[
        {'date':'2026-12-09','clicks':2},{'date':'2026-12-10','clicks':3}],
        'last_processed_at':datetime(2026,12,10,0,0,1,tzinfo=timezone.utc)}
    response = client.get(f'/api/v1/links/{CODE}/analytics')
    validate('analytics',response.json())
    assert response.json()['total_clicks'] == 5
    assert response.json()['last_processed_at'] == '2026-12-10T00:00:01.000000Z'
    assert response.headers['x-served-by'] == response.json()['served_by']


@pytest.mark.parametrize('days,total', [([{'date':'2026-02-30','clicks':1}],1),
    ([{'date':'2026-12-10','clicks':1}],2), ([{'date':'2026-12-10','clicks':-1}],-1),
    ([{'date':'2026-12-10','clicks':True}],1),
    ([{'date':'2026-12-10','clicks':1},{'date':'2026-12-10','clicks':1}],2)])
def test_incoherent_processed_data_fails_closed(reports, days, total):
    client, data, *_ = reports
    data.analytics_data[CODE] = {'total_clicks':total,'daily_clicks':days,'last_processed_at':None}
    assert client.get(f'/api/v1/links/{CODE}/analytics').status_code == 503


@pytest.mark.parametrize('path,status', [('/api/v1/links/ZZZZZZZZ/analytics',404),
    ('/api/v1/links/bad/analytics',422),('/api/v1/reports/not-a-uuid',422),
    ('/api/v1/reports/11111111-1111-4111-8111-111111111111',404),
    ('/api/v1/reports/bad/download',422),('/api/v1/reports/bad/extra/download',422)])
def test_unknown_and_invalid_identifiers(reports,path,status):
    response = reports[0].get(path)
    assert response.status_code == status
    validate('error',response.json())


@pytest.mark.parametrize('key', [None,'','invalid','11111111-1111-1111-8111-111111111111',
                                'AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA'])
def test_invalid_or_missing_key_never_persists(reports,key):
    client,data,publisher,*_ = reports
    headers = {} if key is None else {'Idempotency-Key':key}
    response = client.post(f'/api/v1/links/{CODE}/reports',json={'format':'csv'},headers=headers)
    assert response.status_code == 422 and data.jobs == {} and publisher.report_events == []


@pytest.mark.parametrize('body',[{}, {'format':'pdf'}, {'format':'CSV'}, {'format':'csv','extra':1}])
def test_invalid_report_schema(reports,body):
    client,data,*_ = reports
    response = client.post(f'/api/v1/links/{CODE}/reports',json=body,headers={'Idempotency-Key':str(uuid4())})
    assert response.status_code == 422 and not data.jobs


def test_malformed_report_json_and_unknown_link(reports):
    client,data,*_ = reports
    response = client.post(f'/api/v1/links/{CODE}/reports',content='{',headers={
        'Content-Type':'application/json','Idempotency-Key':str(uuid4())})
    assert response.status_code == 400 and not data.jobs
    assert submit(client,code='ZZZZZZZZ').status_code == 404 and not data.jobs


def test_acceptance_is_durable_and_replay_does_not_publish_again(reports):
    client,data,publisher,*_ = reports
    key = str(uuid4())
    response = submit(client,key)
    assert response.status_code == 202
    validate('report_accepted',response.json())
    job_id = response.json()['job_id']
    assert response.headers['location'] == response.json()['status_url']
    assert data.jobs[job_id]['status'] == 'pending' and data.jobs[job_id]['accepted_at'] is not None
    event = publisher.report_events[0].model_dump()
    validate('report_requested',event)
    assert event['event_id'] == event['payload']['job_id'] == job_id
    assert event['occurred_at'] == event['payload']['requested_at']
    publisher.fail = True
    assert submit(client,key).json() == response.json()
    assert len(data.jobs) == len(publisher.report_events) == 1
    assert submit(client,key,code='ZZZZZZZZ').status_code == 409


@pytest.mark.parametrize('window',['before_confirm','uncertain_confirm','acceptance_write'])
def test_failure_window_preserves_job_and_original_event(reports,window):
    client,data,publisher,*_ = reports
    key = str(uuid4())
    if window == 'before_confirm': publisher.fail = True
    if window == 'acceptance_write': data.fail_acceptance = True
    if window == 'uncertain_confirm':
        def lost_confirmation(event): raise PublicationUnavailable()
        publisher.on_report = lost_confirmation
    first = submit(client,key)
    assert first.status_code == 503 and 'location' not in first.headers
    original = deepcopy(data.jobs[key]['event'])
    assert data.jobs[key]['accepted_at'] is None
    publisher.fail = False
    publisher.on_report = None
    data.fail_acceptance = False
    second = submit(client,key)
    assert second.status_code == 202 and second.json()['job_id'] == key
    assert len(data.jobs) == 1 and data.jobs[key]['event'] == original
    assert all(event.model_dump() == original for event in publisher.report_events)


@pytest.mark.parametrize('state',['processing','completed','failed'])
def test_acceptance_never_overwrites_worker_progress(reports,state):
    client,data,publisher,*_ = reports
    key = str(uuid4())
    updated = now_ms()
    def advance(event): data.jobs[key].update(status=state,updated_at=updated)
    publisher.on_report = advance
    assert submit(client,key).status_code == 202
    assert data.jobs[key]['status'] == state and data.jobs[key]['updated_at'] == updated
    assert submit(client,key).status_code == 202
    assert len(publisher.report_events) == 1


def test_concurrent_first_requests_share_one_logical_job(reports, monkeypatch):
    client,data,publisher,storage,links = reports
    settings = Settings()
    service = ReportService(settings,LinkService(settings,links,publisher),data,publisher,storage)
    key = str(uuid4())
    # Force all first reads to miss before the winning reservation is visible.
    read_job = data.get_job
    barrier = asyncio.Barrier(16)

    async def concurrent_read(job_id):
        result = await read_job(job_id)
        if result is None:
            await asyncio.wait_for(barrier.wait(), timeout=2)
        return result

    monkeypatch.setattr(data, "get_job", concurrent_read)

    async def exercise():
        return await asyncio.gather(*(service.create(CODE,'csv',key) for _ in range(16)))
    receipts = asyncio.run(exercise())
    assert {r['job_id'] for r in receipts} == {key} and len(data.jobs) == 1
    assert publisher.report_events
    assert all(event.model_dump() == data.jobs[key]['event'] for event in publisher.report_events)


@pytest.mark.parametrize('state',['pending','processing','completed','failed'])
def test_status_and_download_state_contracts(reports,state):
    client,data,publisher,storage,_ = reports
    job_id = submit(client).json()['job_id']
    job = data.jobs[job_id]
    job['status'] = state
    if state == 'processing': job['started_at'] = now_ms()
    if state == 'failed':
        job.update(failed_at=now_ms(),error={'code':'REPORT_RETRY_EXHAUSTED','message':'private-worker-detail'})
    if state == 'completed': expected = complete(data,storage,job_id)
    status = client.get('/api/v1/reports/' + job_id)
    assert status.status_code == 200
    validate('report_job',status.json())
    assert ('download_url' in status.json()) == (state == 'completed')
    assert 'private-worker-detail' not in status.text
    download = client.get(f'/api/v1/reports/{job_id}/download')
    if state == 'completed':
        assert download.status_code == 200 and download.content == expected
        assert download.headers['content-type'].startswith('text/csv')
        assert download.headers['content-disposition'] == f'attachment; filename="linqo-report-{job_id}.csv"'
        assert download.headers['x-served-by'] == 'api-report-test'
    else:
        assert download.status_code == 409
        assert download.json()['error']['code'] == ('REPORT_FAILED' if state == 'failed' else 'REPORT_NOT_READY')


@pytest.mark.parametrize('problem',['missing_object','unavailable','unsafe_key','checksum','size'])
def test_download_storage_failures_and_unsafe_keys(reports,problem):
    client,data,_,storage,_ = reports
    job_id = submit(client).json()['job_id']
    complete(data,storage,job_id)
    job = data.jobs[job_id]
    if problem == 'missing_object': storage.objects.clear()
    if problem == 'unavailable': storage.fail = True
    if problem == 'unsafe_key': job['object_key'] = 'reports/../../credentials'
    if problem == 'checksum': job['sha256'] = '0' * 64
    if problem == 'size': job['size_bytes'] += 1
    response = client.get(f'/api/v1/reports/{job_id}/download')
    assert response.status_code == 503 and 'content-disposition' not in response.headers


def test_business_database_failures_are_sanitized(reports):
    client,data,*_ = reports
    job_id = submit(client).json()['job_id']
    data.fail = True
    for response in [client.get(f'/api/v1/links/{CODE}/analytics'),submit(client),
                     client.get('/api/v1/reports/'+job_id),client.get(f'/api/v1/reports/{job_id}/download')]:
        assert response.status_code == 503
        validate('error',response.json())


@pytest.mark.parametrize('confirmation',['ack','nack','none','error'])
def test_report_producer_uses_original_identity_and_requires_ack(monkeypatch,confirmation):
    connection,channel,exchange = AsyncMock(),AsyncMock(),AsyncMock()
    connection.channel.return_value = channel
    channel.get_exchange.return_value = exchange
    monkeypatch.setattr('app.messaging.aio_pika.connect',AsyncMock(return_value=connection))
    exchange.publish.return_value = Basic.Ack(1) if confirmation == 'ack' else Basic.Nack(1) if confirmation == 'nack' else None
    if confirmation == 'error': exchange.publish.side_effect = TimeoutError()
    key = str(uuid4())
    event = ReportRequested(event_id=key,occurred_at='2026-12-10T00:00:00Z',correlation_id=str(uuid4()),
        payload=ReportPayload(job_id=key,code=CODE,format='csv',requested_at='2026-12-10T00:00:00Z'))
    producer = RabbitClickPublisher(Settings(rabbitmq_url='amqp://localhost/'))
    if confirmation == 'ack': asyncio.run(producer.publish_report(event))
    else:
        with pytest.raises(PublicationUnavailable): asyncio.run(producer.publish_report(event))
    message = exchange.publish.call_args.args[0]
    assert exchange.publish.call_args.kwargs['routing_key'] == 'report.requested'
    assert exchange.publish.call_args.kwargs['mandatory'] is True
    assert message.message_id == key and message.correlation_id == event.correlation_id
    assert int(message.delivery_mode) == 2


@pytest.mark.parametrize('failure',['none','read_error','checksum','timeout'])
def test_async_storage_closes_stream_before_response(monkeypatch,failure):
    body = b'known-csv-fixture\n'
    job = {'job_id':str(uuid4()),'size_bytes':len(body),'content_type':'text/csv','sha256':hashlib.sha256(body).hexdigest()}
    job['object_key'] = 'reports/'+job['job_id']+'.csv'
    stream,client,context = AsyncMock(),AsyncMock(),AsyncMock()
    stream.__aenter__.return_value = stream
    stream.read.side_effect = [body,b'']
    if failure == 'read_error': stream.read.side_effect = ConnectionError('private-storage-error')
    if failure == 'timeout':
        async def blocked_read(size): await asyncio.sleep(10)
        stream.read.side_effect = blocked_read
    if failure == 'checksum': job['sha256'] = '0'*64
    client.get_object.return_value = {'ContentLength':len(body),'ContentType':'text/csv','Body':stream}
    context.__aenter__.return_value = client
    session = MagicMock()
    session.create_client.return_value = context
    monkeypatch.setattr('app.object_storage.session',session)
    storage = S3ReportStorage(Settings(s3_endpoint='http://storage:9000',s3_access_key_id='test-only',
        s3_secret_access_key='test-only',storage_timeout=.03))
    if failure == 'none': assert asyncio.run(storage.read(job)) == body
    else:
        with pytest.raises(StorageUnavailable): asyncio.run(storage.read(job))
    stream.__aexit__.assert_awaited_once()
    context.__aexit__.assert_awaited_once()


def test_download_query_cannot_override_object_key(reports):
    client,data,_,storage,_ = reports
    job_id = submit(client).json()['job_id']
    expected = complete(data,storage,job_id)
    response = client.get(f'/api/v1/reports/{job_id}/download',params={'object_key':'private/other.csv','bucket':'other'})
    assert response.status_code == 200 and response.content == expected


def test_partial_storage_configuration_fails_without_echoing_credentials():
    from app.config import load_settings, ConfigurationError
    private = 'test-credential-canary'
    with pytest.raises(ConfigurationError) as error:
        load_settings({'S3_ENDPOINT':'http://storage:9000','S3_ACCESS_KEY_ID':private})
    assert private not in str(error.value)
    assert load_settings({'S3_ENDPOINT':'','S3_ACCESS_KEY_ID':'','S3_SECRET_ACCESS_KEY':''}) == Settings()


def test_paginated_report_history_preserves_all_variants_without_storage_reads(reports):
    client,data,_,storage,_=reports
    ids=[submit(client).json()['job_id'] for _ in range(4)]
    data.jobs[ids[1]].update(status='processing',started_at=now_ms())
    complete(data,storage,ids[2])
    data.jobs[ids[3]].update(status='failed',failed_at=now_ms(),error={'code':'REPORT_PROCESSING_FAILED','message':'private function error'})
    storage.fail=True
    response=client.get('/api/v1/reports')
    assert response.status_code==200
    validate('report_page',response.json())
    assert {item['status'] for item in response.json()['items']}=={'pending','processing','completed','failed'}
    assert 'private function error' not in response.text and 'request_fingerprint' not in response.text
    del data.jobs[ids[2]]['completed_at']
    assert client.get('/api/v1/reports').status_code==503
