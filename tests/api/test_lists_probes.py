"""Additive API 1.1 keysets and real-capability probe behavior with explicit unit doubles."""
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
import jsonschema
import pytest

from app.config import Settings
from app.pagination import Position, encode_cursor
from app.repository import Link
from fakes import create_test_app

TIME = datetime(2026,12,10,tzinfo=timezone.utc)


def validate(name,body):
    source=Path(__file__).resolve().parents[1]/'contracts'/f'{name}.json'
    jsonschema.validate(body,json.loads(source.read_text()),format_checker=jsonschema.FormatChecker())


def test_empty_pages_and_zero_side_effects(client,publisher):
    for path,name in [('/api/v1/links','link_page'),('/api/v1/reports','report_page')]:
        r=client.get(path);assert r.status_code==200;validate(name,r.json())
        assert r.json()=={'items':[],'next_cursor':None,'has_more':False,'served_by':'api-test'}
    assert publisher.events==publisher.report_events==[]


def test_link_keyset_ties_boundaries_and_insert_before_cursor(client,repository):
    for i in range(25):repository.items[f'{i:08d}']=Link(f'{i:08d}','https://example.org/'+str(i),TIME)
    first=client.get('/api/v1/links').json();validate('link_page',first)
    assert len(first['items'])==20 and first['has_more']
    assert first['items'][0]['code']=='00000024'
    repository.items['ZZZZZZZZ']=Link('ZZZZZZZZ','https://example.org/new',TIME)
    last=client.get('/api/v1/links',params={'cursor':first['next_cursor']}).json()
    assert [x['code'] for x in last['items']]==[f'{i:08d}' for i in range(4,-1,-1)]
    assert not last['has_more'] and last['next_cursor'] is None
    assert client.get('/api/v1/links',params={'limit':1}).json()['items'][0]['code']=='ZZZZZZZZ'
    assert len(client.get('/api/v1/links',params={'limit':100}).json()['items'])==26


@pytest.mark.parametrize('value',['0','101','-1','1.0','01','abc'])
@pytest.mark.parametrize('path',['/api/v1/links','/api/v1/reports'])
def test_invalid_limits(client,path,value):
    assert client.get(path,params={'limit':value}).status_code==422


@pytest.mark.parametrize('value',['x','not-a-cursor','='*10,'x'*513])
def test_invalid_cursors(client,value):
    for path in ['/api/v1/links','/api/v1/reports']:
        assert client.get(path,params={'cursor':value}).status_code==422


def test_report_filtered_keysets_and_no_internal_disclosure(client,app):
    data=app.state.reports.repository
    for i in range(5):
        key=str(UUID(int=i,version=4))
        data.jobs[key]={'_id':key,'job_id':key,'code':'Ab3dE9xZ' if i%2 else 'Z9xY8wV7',
            'status':'pending','requested_at':TIME,'updated_at':TIME,'event':{'private':'must-not-leak'},'request_fingerprint':'hidden'}
    first=client.get('/api/v1/reports',params={'code':'Ab3dE9xZ','limit':1}).json();validate('report_page',first)
    assert len(first['items'])==1 and first['has_more']
    second=client.get('/api/v1/reports',params={'code':'Ab3dE9xZ','cursor':first['next_cursor']}).json()
    assert len(second['items'])==1 and second['items'][0]['job_id']!=first['items'][0]['job_id']
    assert 'private' not in json.dumps(first) and 'fingerprint' not in json.dumps(first)
    assert client.get('/api/v1/reports',params={'cursor':first['next_cursor']}).status_code==422
    assert client.get('/api/v1/reports',params={'cursor':first['next_cursor'],'code':'Z9xY8wV7'}).status_code==422
    assert client.get('/api/v1/reports',params={'code':'short'}).status_code==422
    assert client.get('/api/v1/reports',params={'code':'XXXXXXXX'}).json()['items']==[]
    assert client.get('/api/v1/links',params={'cursor':first['next_cursor']}).status_code==422


def test_millisecond_cursor_and_context_validation(client):
    cursor=encode_cursor(Position(TIME.replace(microsecond=1),'Ab3dE9xZ'),'links')
    assert client.get('/api/v1/links',params={'cursor':cursor}).status_code==422
    cursor=encode_cursor(Position(TIME,'Ab3dE9xZ'),'reports')
    assert client.get('/api/v1/reports',params={'cursor':cursor}).status_code==422


def test_list_dependency_failures(client,repository,app):
    repository.fail=True
    assert client.get('/api/v1/links').status_code==503
    app.state.reports.repository.fail=True
    assert client.get('/api/v1/reports').status_code==503


def test_liveness_independent_readiness_uses_both_dependencies(client,repository,publisher):
    good=client.get('/readyz');assert good.status_code==200;validate('readiness',good.json())
    for database,broker in [(True,False),(False,True),(True,True)]:
        repository.fail=database;publisher.fail=broker
        live=client.get('/healthz');assert live.status_code==200;validate('liveness',live.json())
        ready=client.get('/readyz');assert ready.status_code==503;validate('readiness',ready.json())
        assert ready.json()['dependencies']['mongodb']['status']==('down' if database else 'up')
        assert ready.json()['dependencies']['rabbitmq']['status']==('down' if broker else 'up')
        assert ready.headers['x-served-by']=='api-test'


def test_readiness_deadlines(repository,publisher):
    repository.delay=publisher.delay=10
    app=create_test_app(Settings(database_timeout=.02,publisher_timeout=.02),repository=repository,publisher=publisher)
    with TestClient(app) as client:
        assert client.get('/healthz').status_code==200
        assert client.get('/readyz').status_code==503
