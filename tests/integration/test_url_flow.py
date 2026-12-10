"""Real API/storage/broker checks. Consuming test events is not an analytics worker."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path
import json
import time
import uuid

import httpx2 as httpx
import jsonschema
import pytest

from app.config import Settings
from app.repository import MongoLinkRepository, Link, CodeCollision

pytestmark = pytest.mark.integration
CONTRACTS = Path(__file__).resolve().parents[1] / 'contracts'


def validate(name, value):
    jsonschema.validate(value, json.loads((CONTRACTS / (name + '.json')).read_text()),
                        format_checker=jsonschema.FormatChecker())


def create(stack, url='https://example.org/article?topic=distributed%20systems#details'):
    response = stack.request('POST', '/api/v1/links', json={'original_url':url})
    assert response.status_code == 201, response.text
    validate('link', response.json())
    return response.json()


def consume_click(stack):
    connection = stack.rabbit()
    try:
        channel = connection.channel()
        method, properties, body = channel.basic_get('linqo.clicks.v1', auto_ack=False)
        assert method is not None, 'Confirmed click did not reach its real durable queue'
        event = json.loads(body)
        validate('click', event)
        assert properties.content_type == 'application/json' and properties.delivery_mode == 2
        assert properties.message_id == event['event_id']
        assert properties.correlation_id == event['correlation_id']
        assert event['occurred_at'] == event['payload']['clicked_at']
        channel.basic_ack(method.delivery_tag)
        stack.evidence['observations'].setdefault('consumed_clicks', []).append({
            'event':event, 'delivery_mode':properties.delivery_mode, 'content_type':properties.content_type,
            'message_id':properties.message_id, 'correlation_id':properties.correlation_id})
        return event
    finally:
        connection.close()


def test_real_end_to_end_persistence_and_load_balancing(stack):
    link = create(stack)
    code = link['code']
    response = stack.request('GET', '/api/v1/links/' + code)
    assert response.status_code == 200 and response.json()['original_url'] == link['original_url']
    assert response.headers['x-served-by'] == response.json()['served_by']
    response = stack.request('GET', '/r/' + code)
    assert response.status_code == 302
    assert response.headers['location'] == link['original_url']
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['x-served-by'] in {'api-1','api-2'}
    assert consume_click(stack)['payload']['code'] == code
    identities = {stack.request('GET','/api/v1/links/' + code).json()['served_by'] for _ in range(12)}
    assert identities == {'api-1','api-2'}
    # Each real API reads the same persistent record before and after both processes restart.
    stack.dc('restart','api-1','api-2',timeout=60)
    stack.wait_api()
    values = []
    for service in ['api-1','api-2']:
        port = stack.host_port(service,8000)
        with httpx.Client(trust_env=False) as direct:
            response = direct.get(f'http://127.0.0.1:{port}/api/v1/links/{code}')
        assert response.status_code == 200
        assert response.json()['served_by'] == service
        assert {k:v for k,v in response.json().items() if k != 'served_by'} == {k:v for k,v in link.items() if k != 'served_by'}
        values.append(response.json())
    stack.evidence['observations']['end_to_end'] = {'code':code,'both_identities':sorted(identities),'after_api_restart':values}


def test_real_repository_atomic_uniqueness_and_case_sensitivity(stack):
    uri = stack.mongo_uri()
    async def verify():
        settings = Settings(mongodb_uri=uri)
        first, second = MongoLinkRepository(settings), MongoLinkRepository(settings)
        now = datetime.now(timezone.utc)
        code = 'A' + uuid.uuid4().hex[:6] + 'Z'
        link = Link(code,'https://example.org/atomic',now)
        try:
            results = await asyncio.gather(first.insert(link), second.insert(link), return_exceptions=True)
            assert sum(value is None for value in results) == 1
            assert sum(isinstance(value,CodeCollision) for value in results) == 1
            lower = Link(code.lower(),link.original_url,now)
            await second.insert(lower)
            assert (await first.get(code)).code == code
            assert (await first.get(code.lower())).code == code.lower()
            assert first.collection.write_concern.document['w'] == 'majority'
            return {'concurrent_inserts':2,'successful_inserts':1,'atomic_collisions':1,'case_sensitive':True}
        finally:
            await first.close()
            await second.close()
    stack.evidence['observations']['atomic_unique_id'] = asyncio.run(verify())


def test_real_unroutable_publication_returns_503_without_redirect(stack):
    link = create(stack)
    connection = stack.rabbit()
    channel = connection.channel()
    channel.queue_unbind('linqo.clicks.v1','linqo.events.v1','click.recorded')
    try:
        response = stack.request('GET','/r/' + link['code'])
        assert response.status_code == 503 and 'location' not in response.headers
        validate('error',response.json())
        assert response.json()['error']['code'] == 'DEPENDENCY_UNAVAILABLE'
    finally:
        channel.queue_bind('linqo.clicks.v1','linqo.events.v1','click.recorded')
        connection.close()
    assert stack.request('GET','/r/' + link['code']).status_code == 302
    assert consume_click(stack)['payload']['code'] == link['code']


def test_real_broker_failure_and_connection_recovery(stack):
    link = create(stack)
    stack.dc('stop','--timeout','10','rabbitmq')
    try:
        before = time.monotonic()
        response = stack.request('GET','/r/' + link['code'])
        elapsed = time.monotonic() - before
        assert response.status_code == 503 and 'location' not in response.headers
        assert elapsed < 4, 'Broker failure exceeded its bounded confirmation budget'
        assert stack.request('GET','/api/v1/links/' + link['code']).status_code == 200
        stack.evidence['observations']['broker_failure'] = {'status':503,'seconds':round(elapsed,3)}
    finally:
        stack.recover('rabbitmq')
    assert stack.request('GET','/r/' + link['code']).status_code == 302
    assert consume_click(stack)['payload']['code'] == link['code']


def test_real_database_failure_and_recovery(stack):
    link = create(stack)
    stack.dc('stop','--timeout','10','mongodb-test')
    try:
        before = time.monotonic()
        response = stack.request('GET','/api/v1/links/' + link['code'])
        elapsed = time.monotonic() - before
        assert response.status_code == 503 and elapsed < 3
        validate('error',response.json())
        response = stack.request('POST','/api/v1/links',json={'original_url':'https://example.org/unavailable'})
        assert response.status_code == 503 and 'location' not in response.headers
        stack.evidence['observations']['database_failure'] = {'status':503,'seconds':round(elapsed,3)}
    finally:
        stack.recover('mongodb-test')
    assert stack.request('GET','/api/v1/links/' + link['code']).status_code == 200


def test_durable_topology_and_confirmed_event_survive_broker_restart(stack):
    link = create(stack)
    assert stack.request('GET','/r/' + link['code']).status_code == 302
    stack.dc('restart','rabbitmq',timeout=60)
    stack.recover('rabbitmq')
    assert consume_click(stack)['payload']['code'] == link['code']
    connection = stack.rabbit()
    try:
        channel = connection.channel()
        for exchange in ['linqo.events.v1','linqo.dead.v1','linqo.probes.v1']:
            channel.exchange_declare(exchange,exchange_type='direct',durable=True)
        for queue in ['linqo.clicks.v1','linqo.reports.v1','linqo.dead.v1','linqo.probes.v1']:
            channel.queue_declare(queue,durable=True,arguments={'x-queue-type':'classic'})
        stack.evidence['observations']['durable_topology'] = 'Redeclared identical durable topology without mismatch after broker restart; confirmed persistent click consumed'
    finally:
        connection.close()


def test_real_request_log_privacy(stack):
    marker = 'private-canary-' + uuid.uuid4().hex
    link = create(stack,'https://example.org/' + marker + '?token=' + marker)
    response = stack.client.get('/r/' + link['code'],headers={'Authorization':'Bearer ' + marker,'User-Agent':marker})
    assert response.status_code == 302
    assert consume_click(stack)['payload']['code'] == link['code']
    for service in ['api-1','api-2','nginx']:
        raw = stack.dc('logs','--no-color','--no-log-prefix',service)
        assert marker not in raw and link['original_url'] not in raw
        stack.evidence['observations'][service + '_privacy'] = 'PASS: destination/path/query/header canary absent'
