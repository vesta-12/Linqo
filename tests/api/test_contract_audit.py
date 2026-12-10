"""Regression cases for JSON transport defects confirmed during B.4."""
from uuid import uuid4

import pytest


@pytest.mark.parametrize('operation',['link','report'])
@pytest.mark.parametrize('case',['invalid_utf8','nonfinite_json','unsupported_json_media'])
def test_json_transport_matches_contract(client,app,publisher,operation,case):
    if operation == 'link':
        path,field,value = '/api/v1/links','original_url','"https://example.org"'
    else:
        code = client.post('/api/v1/links',json={'original_url':'https://example.org'}).json()['code']
        path,field,value = f'/api/v1/links/{code}/reports','format','"csv"'
    body = ('{"'+field+'":'+value+'}').encode()
    media,status,error = 'application/json',400,'MALFORMED_JSON'
    if case == 'invalid_utf8': body = b'\xff'
    if case == 'nonfinite_json': body = ('{"'+field+'":NaN}').encode()
    if case == 'unsupported_json_media':
        media,status,error = 'application/vnd.example+json',422,'INVALID_REQUEST'
    response = client.post(path,content=body,headers={'Content-Type':media,'Idempotency-Key':str(uuid4())})
    assert response.status_code == status
    assert response.json()['error']['code'] == error
    assert response.headers['x-served-by'] == response.json()['served_by'] == 'api-test'
    assert publisher.report_events == [] and publisher.events == []
    assert app.state.reports.repository.jobs == {}


@pytest.mark.parametrize('operation',['link','report'])
def test_valid_json_charset_and_missing_body_keep_previous_semantics(client,operation):
    if operation == 'link':
        path,body,status = '/api/v1/links',b'{"original_url":"https://example.org"}',201
    else:
        code = client.post('/api/v1/links',json={'original_url':'https://example.org'}).json()['code']
        path,body,status = f'/api/v1/links/{code}/reports',b'{"format":"csv"}',202
    headers = {'Content-Type':'application/json; charset=utf-8','Idempotency-Key':str(uuid4())}
    assert client.post(path,content=body,headers=headers).status_code == status
    assert client.post(path,content=b'',headers=headers).status_code == 422
