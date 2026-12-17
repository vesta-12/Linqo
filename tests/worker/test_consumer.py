"""Click handler outage semantics, consume backoff and report retry/renew/reconcile; fakes only."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

import aio_pika
import pytest
from pamqp.commands import Basic
from pymongo.errors import PyMongoError, ServerSelectionTimeoutError

from worker import main, report_consumer
from worker.clicks import ClickStore, Retryable
from worker.health import ConsumerFlag
from worker.report_events import InvalidEvent
from worker.report_store import LeaseLost, ReportFailure

ID = '11111111-1111-4111-8111-111111111111'


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 20))


class Msg:
    message_id = ID
    correlation_id = ID
    content_type = 'application/json'
    delivery_mode = 2
    routing_key = 'click.recorded'
    body = b'{}'

    def __init__(self):
        self.acked = 0

    async def ack(self):
        self.acked += 1


class Dead:
    def __init__(self):
        self.published = []

    async def publish(self, message, **kw):
        self.published.append((message, kw))
        return Basic.Ack()


class Store:
    def __init__(self, results, up=True):
        self.results, self.up, self.calls = list(results), up, 0

    def process(self, event):
        self.calls += 1
        result = self.results.pop(0) if self.results else 'processed'
        if isinstance(result, Exception):
            raise result
        return result

    def available(self):
        return self.up


@pytest.fixture
def click(monkeypatch):
    monkeypatch.setattr(main, 'validate_click', lambda *a, **k: {'event_id': ID})
    monkeypatch.setattr(main, 'log', lambda *a, **k: None)

    async def fast(delay):
        pass
    monkeypatch.setattr(main.asyncio, 'sleep', fast)


def test_outage_raises_without_ack_or_dead_letter(click):
    message, dead, store = Msg(), Dead(), Store([Retryable('x')], up=False)
    with pytest.raises(main.StorageOutage):
        run(main.handle(message, store, dead))
    assert message.acked == 0 and not dead.published and store.calls == 1


def test_available_but_failing_dead_letters_after_three(click, monkeypatch):
    delays = []

    async def wait(seconds):
        delays.append(seconds)

    monkeypatch.setattr(main.asyncio, "sleep", wait)
    message, dead = Msg(), Dead()
    store = Store([Retryable('x'), PyMongoError('y'), Retryable('z')])
    run(main.handle(message, store, dead))
    assert store.calls == 3 and message.acked == 1 and len(dead.published) == 1
    assert delays == [1, 2]
    policy = (Path(__file__).parents[2] / "api/messages.md").read_text(encoding="utf-8")
    assert f"| Click | {store.calls} | {', '.join(map(str, delays))} |" in policy
    assert dead.published[0][1]['routing_key'] == 'retry_exhausted'


def test_recovery_on_second_attempt_acks_once(click):
    message, dead, store = Msg(), Dead(), Store([PyMongoError('failover')])
    run(main.handle(message, store, dead))
    assert store.calls == 2 and message.acked == 1 and not dead.published


def test_available_checks_writable_primary():
    def check(value):
        def command(name):
            if isinstance(value, Exception):
                raise value
            return value
        client = SimpleNamespace(admin=SimpleNamespace(command=command))
        return ClickStore.available(SimpleNamespace(client=client))
    assert check({'isWritablePrimary': True}) is True
    assert check({'isWritablePrimary': False}) is False
    assert check(ServerSelectionTimeoutError('down')) is False


class Iter:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def __anext__(self):
        return Msg()


class Queue:
    def iterator(self):
        return Iter()


class Channel:
    async def set_qos(self, **kw):
        pass

    async def get_queue(self, name, ensure=True):
        return Queue()

    async def get_exchange(self, name, ensure=True):
        return object()


class Conn:
    is_closed = False

    async def channel(self, **kw):
        return Channel()

    async def close(self):
        pass


def test_consume_backoff_grows_across_outages_and_resets_after_success(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://fake')

    async def connect(*a, **k):
        return Conn()
    monkeypatch.setattr(aio_pika, 'connect', connect)
    stop, delays, events = asyncio.Event(), [], []
    script = [main.StorageOutage] * 5 + [None, main.StorageOutage, main.StorageOutage]

    async def pause(_, delay):
        delays.append(delay)
    monkeypatch.setattr(main, 'pause', pause)

    async def handler(message, store, dead):
        step = script.pop(0)
        if not script:
            stop.set()
        if step:
            raise step()
    run(main.consume(None, stop, handler=handler, logger=lambda o, **k: events.append(o), flag=ConsumerFlag()))
    # reconnects after an outage do not reset the delay; a handled message does
    assert delays == [1, 2, 4, 8, 15] + [1]
    assert events.count("storage_outage") == 7


def test_consume_normal_reconnect_resets_delay(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://fake')
    stop, delays = asyncio.Event(), []
    attempts = {'n': 0}

    async def connect(*a, **k):
        attempts['n'] += 1
        if attempts['n'] in (1, 2):
            raise ConnectionError('down')
        if attempts['n'] == 3:
            return Conn()
        stop.set()
        raise ConnectionError('down')
    monkeypatch.setattr(aio_pika, 'connect', connect)

    async def pause(_, delay):
        delays.append(delay)
    monkeypatch.setattr(main, 'pause', pause)

    async def handler(message, store, dead):
        raise RuntimeError('broker gone')
    run(main.consume(None, stop, handler=handler, logger=lambda *a, **k: None, flag=ConsumerFlag()))
    # connect failures grow (1,2); a successful connect resets so the next pause is 1
    assert delays[:3] == [1, 2, 1]


# ---- reports ----

class RStore:
    def __init__(self, fail_times=0, renew=None):
        self.fail_times, self.renew_script, self.failed = fail_times, list(renew or []), []
        self.completed = 0

    def record_attempt(self, key, token):
        pass

    def freeze(self, key, token):
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError('function unavailable')
        return {}, 'h'

    def complete(self, key, token, verified):
        self.completed += 1

    def fail(self, key, token, code):
        self.failed.append(code)

    def renew(self, key, token):
        step = self.renew_script.pop(0)
        if isinstance(step, Exception):
            raise step


@pytest.fixture
def report(monkeypatch):
    monkeypatch.setattr(report_consumer, 'log', lambda *a, **k: None)
    monkeypatch.setattr(report_consumer, 'RETRY_DELAYS', (0, 0, 0, 0, 0))

    async def verified(event, snapshot, hashed):
        return {}
    monkeypatch.setattr(report_consumer, 'invoke_verified', verified)


def test_report_survives_five_transient_failures(report):
    store = RStore(fail_times=5)
    assert run(report_consumer.process_claim(store, {'event_id': ID}, 't')) == ('completed', 6)
    assert store.failed == []


def test_report_fails_after_last_attempt(report):
    store = RStore(fail_times=6)
    assert run(report_consumer.process_claim(store, {'event_id': ID}, 't')) == ('retry_exhausted', 6)
    assert store.failed == ['REPORT_RETRY_EXHAUSTED']


def test_report_permanent_error_and_lease_lost_are_immediate(report, monkeypatch):
    store = RStore()
    store.freeze = lambda k, t: (_ for _ in ()).throw(ReportFailure('x'))
    assert run(report_consumer.process_claim(store, {'event_id': ID}, 't')) == ('failed', 1)
    store.freeze = lambda k, t: (_ for _ in ()).throw(LeaseLost())
    with pytest.raises(LeaseLost):
        run(report_consumer.process_claim(store, {'event_id': ID}, 't'))


def test_renew_loop_survives_mongo_error_and_stops_on_lease_lost(monkeypatch):
    monkeypatch.setattr(report_consumer, 'log', lambda *a, **k: None)
    sleeps = []

    async def sleep(delay):
        sleeps.append(delay)
    monkeypatch.setattr(report_consumer.asyncio, 'sleep', sleep)
    store = RStore(renew=[PyMongoError('blip'), None, LeaseLost()])
    with pytest.raises(LeaseLost):
        run(report_consumer.renew_loop(store, ID, 't'))
    assert sleeps == [20, 2, 20]


def test_reconcile_marks_only_after_confirm(monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL', 'amqp://fake')
    monkeypatch.setattr(report_consumer, 'log', lambda *a, **k: None)
    monkeypatch.setattr(report_consumer, 'validate_requested', lambda e: e)
    monkeypatch.setattr(report_consumer, 'canonical', lambda e: b'{}')
    order = []

    class Exchange:
        def __init__(self, ack):
            self.ack = ack

        async def publish(self, *a, **k):
            order.append('publish')
            return Basic.Ack() if self.ack else None

    class Ch(Channel):
        def __init__(self, ack):
            self.ack = ack

        async def get_exchange(self, name, ensure=True):
            return Exchange(self.ack)

    class C(Conn):
        def __init__(self, ack):
            self.ack = ack

        async def channel(self, **kw):
            return Ch(self.ack)

    class S:
        def recover_expired(self):
            return 0

        def pending_events(self):
            return [{'event_id': ID, 'correlation_id': ID}]

        def mark_republished(self, key):
            order.append('mark')

    for ack, expected in ((False, ['publish']), (True, ['publish', 'mark'])):
        order.clear()
        stop = asyncio.Event()

        async def connect(*a, **k):
            return C(ack)
        monkeypatch.setattr(aio_pika, 'connect', connect)

        async def waiter(coro, timeout):
            stop.set()
            coro.close()
        monkeypatch.setattr(report_consumer.asyncio, 'wait_for', waiter)
        asyncio.run(report_consumer.reconcile(S(), stop))
        assert order == expected
