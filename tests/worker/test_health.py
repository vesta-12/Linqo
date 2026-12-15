"""Worker health server and consumer readiness flags; no Docker, no broker."""
import asyncio
import json
import threading
import time

import pytest
from pymongo import _csot

from worker import health, main
from worker.health import ConsumerFlag, HealthServer, HealthState, MongoProbe


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 20))


class Probe:
    def __init__(self, value=True):
        self.value = value
        self.calls = 0

    async def __call__(self):
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class Up:
    """Stands in for a connection that the flag may consider open."""

    is_closed = False


def state_with(clicks=False, reports=False):
    state = HealthState()
    if clicks:
        state.clicks.set_up(Up())
    if reports:
        state.reports.set_up(Up())
    return state


async def started(state, probe):
    return await HealthServer(state, probe, host='127.0.0.1', port=0).start()


async def exchange(server, payload, half_close=False):
    reader, writer = await asyncio.open_connection('127.0.0.1', server.bound_port)
    writer.write(payload)
    await writer.drain()
    if half_close:
        writer.write_eof()
    data = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    return data


def parse(data):
    head, _, body = data.partition(b'\r\n\r\n')
    lines = head.decode().split('\r\n')
    status = int(lines[0].split(' ')[1])
    headers = dict(line.split(': ', 1) for line in lines[1:])
    return status, headers, json.loads(body) if body else None


async def get(server, path, method='GET'):
    request = f'{method} {path} HTTP/1.1\r\nHost: worker\r\n\r\n'.encode()
    return parse(await exchange(server, request))


def test_healthz_never_depends_on_anything():
    async def scenario():
        server = await started(HealthState(), Probe(RuntimeError('boom')))
        try:
            status, headers, body = await get(server, '/healthz')
            assert (status, body) == (200, {'status': 'alive'})
            assert headers['Connection'] == 'close'
            assert headers['Content-Type'] == 'application/json'
            assert int(headers['Content-Length']) > 0
        finally:
            await server.aclose()

    run(scenario())


@pytest.mark.parametrize('clicks', [True, False])
@pytest.mark.parametrize('reports', [True, False])
@pytest.mark.parametrize('mongo', [True, False])
def test_readyz_combinations(clicks, reports, mongo):
    async def scenario():
        server = await started(state_with(clicks, reports), Probe(mongo))
        try:
            return await get(server, '/readyz')
        finally:
            await server.aclose()

    status, _, body = run(scenario())
    ready = clicks and reports and mongo
    assert status == (200 if ready else 503)
    assert body == {
        'status': 'ready' if ready else 'not_ready',
        'checks': {'clicks_consumer': clicks, 'reports_consumer': reports, 'mongodb': mongo},
    }


def test_readyz_treats_failing_mongo_check_as_false():
    async def scenario():
        server = await started(state_with(True, True), Probe(RuntimeError('boom')))
        try:
            return await get(server, '/readyz')
        finally:
            await server.aclose()

    status, _, body = run(scenario())
    assert status == 503
    assert body['checks']['mongodb'] is False


def test_unknown_path_is_404_and_wrong_method_is_405():
    async def scenario():
        server = await started(state_with(True, True), Probe(True))
        try:
            results = {
                'path': await get(server, '/metrics'),
                'root': await get(server, '/'),
                'post_health': await get(server, '/healthz', 'POST'),
                'post_ready': await get(server, '/readyz', 'POST'),
                'head': await get(server, '/healthz', 'HEAD'),
                'query': await get(server, '/healthz?x=1'),
                'missing_path_post': await get(server, '/nope', 'POST'),
            }
        finally:
            await server.aclose()
        return results

    results = run(scenario())
    assert results['path'][0] == 404
    assert results['root'][0] == 404
    assert results['missing_path_post'][0] == 404
    for name in ('post_health', 'post_ready', 'head'):
        status, headers, _ = results[name]
        assert status == 405
        assert headers['Allow'] == 'GET'
    assert results['query'][0] == 200


def test_garbage_oversized_and_stalled_clients_do_not_hurt_the_server(monkeypatch):
    monkeypatch.setattr(health, 'READ_TIMEOUT', 0.3)

    async def scenario():
        server = await started(state_with(True, True), Probe(True))
        try:
            stalled = await asyncio.open_connection('127.0.0.1', server.bound_port)
            half = await asyncio.open_connection('127.0.0.1', server.bound_port)
            half[1].write(b'GET /healthz HTT')
            await half[1].drain()
            garbage = parse(await exchange(server, b'\x00\xff\xfe garbage\r\n\r\n'))
            huge = parse(await exchange(server, b'GET /healthz HTTP/1.1\r\nX: ' + b'a' * 20000 + b'\r\n\r\n'))
            disconnect = await exchange(server, b'GET /hea', half_close=True)
            alive = await get(server, '/healthz')
            # Stalled clients are dropped after the read timeout.
            assert await asyncio.wait_for(stalled[0].read(), 3) == b''
            assert await asyncio.wait_for(half[0].read(), 3) == b''
            after = await get(server, '/readyz')
            return garbage, huge, disconnect, alive, after
        finally:
            await server.aclose()

    garbage, huge, disconnect, alive, after = run(scenario())
    assert garbage[0] == 400
    assert huge[0] == 431
    assert disconnect == b''
    assert alive[0] == 200
    assert after[0] == 200


def test_aclose_is_prompt_with_idle_clients():
    async def scenario():
        server = await started(HealthState(), Probe(True))
        idle = await asyncio.open_connection('127.0.0.1', server.bound_port)
        await asyncio.sleep(0.05)
        began = time.monotonic()
        await server.aclose()
        elapsed = time.monotonic() - began
        idle[1].close()
        return elapsed

    assert run(scenario()) < 2.5


def test_bind_failure_is_raised():
    async def scenario():
        first = await started(HealthState(), Probe(True))
        try:
            with pytest.raises(OSError):
                await HealthServer(HealthState(), Probe(True), host='127.0.0.1', port=first.bound_port).start()
        finally:
            await first.aclose()

    run(scenario())


class FakeAdmin:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = 0
        self.timeouts = []
        self.release = threading.Event()

    def command(self, name):
        assert name == 'hello'
        self.calls += 1
        self.timeouts.append(_csot.get_timeout())
        return self.behaviour(self)


class FakeClient:
    def __init__(self, behaviour):
        self.admin = FakeAdmin(behaviour)


def test_mongo_probe_requires_writable_primary_with_budget():
    primary = FakeClient(lambda a: {'isWritablePrimary': True})
    secondary = FakeClient(lambda a: {'isWritablePrimary': False, 'secondary': True})

    def failing(admin):
        raise RuntimeError('no primary')

    broken = FakeClient(failing)
    assert run(MongoProbe(primary)()) is True
    assert run(MongoProbe(secondary)()) is False
    assert run(MongoProbe(broken)()) is False
    assert primary.admin.timeouts == [pytest.approx(0.7, abs=0.05)]


def test_hung_mongo_check_is_bounded_and_not_stacked():
    def hang(admin):
        admin.release.wait(10)
        return {'isWritablePrimary': True}

    client = FakeClient(hang)

    async def scenario():
        probe = MongoProbe(client, wait=0.2)
        began = time.monotonic()
        first = await probe()
        second = await probe()
        third = await probe()
        elapsed = time.monotonic() - began
        calls_while_hung = client.admin.calls
        client.admin.release.set()
        await asyncio.sleep(0.1)
        recovered = await probe()
        return first, second, third, elapsed, calls_while_hung, recovered

    first, second, third, elapsed, calls_while_hung, recovered = run(scenario())
    assert (first, second, third) == (False, False, False)
    assert elapsed < 1.5
    assert calls_while_hung == 1
    assert recovered is True
    assert client.admin.calls == 2


def test_readyz_answers_within_a_second_while_mongo_hangs():
    release = threading.Event()

    def hang(admin):
        release.wait(10)
        return {'isWritablePrimary': True}

    async def scenario():
        server = await started(state_with(True, True), MongoProbe(FakeClient(hang), wait=0.9))
        try:
            began = time.monotonic()
            result = await get(server, '/readyz')
            return result, time.monotonic() - began
        finally:
            release.set()
            await server.aclose()

    (status, _, body), elapsed = run(scenario())
    assert status == 503
    assert body['checks'] == {'clicks_consumer': True, 'reports_consumer': True, 'mongodb': False}
    assert elapsed < 1.0


def test_flag_follows_connection_state():
    flag = ConsumerFlag()
    assert flag.connected is False
    connection = Up()
    flag.set_up(connection)
    assert flag.connected is True
    connection.is_closed = True
    assert flag.connected is False
    flag.set_up(Up())
    assert flag.connected is True
    flag.set_down()
    assert flag.connected is False


class FakeIterator:
    def __init__(self, owner):
        self.owner = owner

    async def __aenter__(self):
        self.owner.iterator_open = True
        return self

    async def __aexit__(self, *exc):
        self.owner.iterator_open = False

    async def __anext__(self):
        await self.owner.deliver.wait()
        raise ConnectionError('connection lost')


class FakeQueue:
    def __init__(self, owner):
        self.owner = owner

    def iterator(self):
        return FakeIterator(self.owner)


class FakeChannel:
    def __init__(self, owner):
        self.owner = owner

    async def set_qos(self, prefetch_count):
        pass

    async def get_queue(self, name, ensure=True):
        return FakeQueue(self.owner)

    async def get_exchange(self, name, ensure=True):
        return object()


class FakeConnection:
    def __init__(self, owner):
        self.owner = owner
        self.is_closed = False

    async def channel(self, **kwargs):
        return FakeChannel(self.owner)

    async def close(self):
        self.is_closed = True


class FakeBroker:
    def __init__(self, failures=0):
        self.failures = failures
        self.connects = 0
        self.iterator_open = False
        self.deliver = asyncio.Event()
        self.connections = []

    async def connect(self, url, timeout=None):
        self.connects += 1
        if self.failures:
            self.failures -= 1
            raise OSError('broker down')
        connection = FakeConnection(self)
        self.connections.append(connection)
        return connection


async def until(condition, limit=5):
    deadline = time.monotonic() + limit
    while not condition():
        assert time.monotonic() < deadline, 'condition not reached'
        await asyncio.sleep(0.01)


def test_consume_sets_flag_on_connect_and_clears_on_loss(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://example/')

    async def scenario():
        broker = FakeBroker()
        monkeypatch.setattr(main.aio_pika, 'connect', broker.connect)
        flag = ConsumerFlag()
        stop = asyncio.Event()
        task = asyncio.ensure_future(main.consume(object(), stop, flag=flag, logger=lambda *a, **k: None))
        assert flag.connected is False
        await until(lambda: flag.connected)
        assert broker.iterator_open is True
        # The connection drops: readiness flips at once, before any reconnect.
        broker.connections[0].is_closed = True
        assert flag.connected is False
        broker.connections[0].is_closed = False
        broker.deliver.set()  # the iterator now fails like a lost connection
        await until(lambda: not flag.connected)
        stop.set()
        await asyncio.wait_for(task, 5)
        return flag.connected

    assert run(scenario()) is False


def test_consume_flag_stays_false_while_broker_is_down(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://example/')

    async def scenario():
        broker = FakeBroker(failures=100)
        monkeypatch.setattr(main.aio_pika, 'connect', broker.connect)
        flag = ConsumerFlag()
        stop = asyncio.Event()
        task = asyncio.ensure_future(main.consume(object(), stop, flag=flag, logger=lambda *a, **k: None))
        await until(lambda: broker.connects >= 1)
        assert flag.connected is False
        stop.set()
        await asyncio.wait_for(task, 5)
        return flag.connected

    assert run(scenario()) is False


def test_consume_still_works_without_a_flag(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://example/')

    async def scenario():
        broker = FakeBroker()
        monkeypatch.setattr(main.aio_pika, 'connect', broker.connect)
        stop = asyncio.Event()
        task = asyncio.ensure_future(main.consume(object(), stop, logger=lambda *a, **k: None))
        await until(lambda: broker.iterator_open)
        stop.set()
        await asyncio.wait_for(task, 5)
        return broker.connections[0].is_closed

    assert run(scenario()) is True
