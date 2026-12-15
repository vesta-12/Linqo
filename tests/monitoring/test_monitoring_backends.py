"""MongoDB, RabbitMQ and MinIO probes against in-memory fakes."""
import asyncio
import json
from types import SimpleNamespace

import aio_pika
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

from monitoring import probes as probes_module
from monitoring.config import Settings
from monitoring.probes import MongoProbe, RabbitProbe, S3Probe, run_probe

PRIMARY = {"isWritablePrimary": True, "secondary": False}
SECONDARY = {"isWritablePrimary": False, "secondary": True}
ARBITER = {"isWritablePrimary": False, "secondary": False, "arbiterOnly": True}


# ---------------------------------------------------------------- MongoDB


class FakeCollection:
    def __init__(self, behaviour=None) -> None:
        self.behaviour = behaviour
        self.writes = []

    async def update_one(self, query, update, upsert=False):
        if self.behaviour is not None:
            await self.behaviour()
        self.writes.append((query, update, upsert))


class FakeMember:
    def __init__(self, hello) -> None:
        self.hello = hello
        self.admin = self

    async def command(self, name):
        assert name == "hello"
        if isinstance(self.hello, BaseException):
            raise self.hello
        if callable(self.hello):
            return await self.hello()
        return self.hello


def mongo_probe(collection=None, **members) -> MongoProbe:
    probe = MongoProbe("mongodb://monitor:pw@mongo1:27017/?replicaSet=rs0", "linqo", (), 0.25)
    probe._sentinels = collection or FakeCollection()
    probe._members = {name: FakeMember(hello) for name, hello in members.items()}
    return probe


def healthy_members():
    return {"mongo1": PRIMARY, "mongo2": SECONDARY, "mongo3": SECONDARY}


async def hang():
    await asyncio.sleep(30)


def observe(probe, timeout=1.0):
    return asyncio.run(run_probe(probe, timeout))


def test_mongo_healthy_replica_set():
    collection = FakeCollection()
    result = observe(mongo_probe(collection, **healthy_members()))
    assert (result.status, result.error) == ("up", None)
    assert result.details == {
        "majority_write": True,
        "primary": "mongo1",
        "mongo1": "primary",
        "mongo2": "secondary",
        "mongo3": "secondary",
    }
    query, update, upsert = collection.writes[0]
    assert query == {"_id": "monitor"}
    assert "checked_at" in update["$set"]
    assert upsert is True


def test_mongo_member_unreachable_is_degraded():
    members = {**healthy_members(), "mongo3": ServerSelectionTimeoutError("mongo3.internal refused")}
    result = observe(mongo_probe(**members))
    assert (result.status, result.error) == ("degraded", "check_failed")
    assert result.details["mongo3"] == "unreachable"
    assert result.details["majority_write"] is True


def test_mongo_other_state_and_missing_primary_are_degraded():
    result = observe(mongo_probe(mongo1=SECONDARY, mongo2=SECONDARY, mongo3=ARBITER))
    assert (result.status, result.error) == ("degraded", "check_failed")
    assert result.details["primary"] is None
    assert result.details["mongo3"] == "other"


def test_mongo_write_failure_is_down_but_members_are_still_reported():
    async def refuse():
        raise OperationFailure("not authorized for mongodb://monitor:pw@mongo1")

    result = observe(mongo_probe(FakeCollection(refuse), **healthy_members()))
    assert (result.status, result.error) == ("down", "check_failed")
    assert result.details["majority_write"] is False
    assert result.details["primary"] == "mongo1"
    assert "pw" not in json.dumps(result.details)


def test_mongo_write_without_servers_is_unreachable():
    async def no_server():
        raise ServerSelectionTimeoutError("no servers")

    result = observe(mongo_probe(FakeCollection(no_server), **healthy_members()))
    assert (result.status, result.error) == ("down", "unreachable")


def test_mongo_hanging_member_does_not_hide_the_others():
    members = {**healthy_members(), "mongo2": hang}
    result = observe(mongo_probe(**members))
    assert (result.status, result.error) == ("degraded", "check_failed")
    assert result.details["mongo1"] == "primary"
    assert result.details["mongo2"] == "unreachable"
    assert result.details["mongo3"] == "secondary"


def test_mongo_hanging_write_is_down_timeout_with_members_reported():
    result = observe(mongo_probe(FakeCollection(hang), **healthy_members()))
    assert (result.status, result.error) == ("down", "timeout")
    assert result.details["majority_write"] is False
    assert result.details["mongo1"] == "primary"


# ---------------------------------------------------------------- RabbitMQ


class FakeMessage:
    def __init__(self, body: bytes, **attributes) -> None:
        self.body = body
        self.attributes = attributes
        self.acked = False

    async def ack(self) -> None:
        self.acked = True


class FakeQueue:
    def __init__(self, depth: int = 0) -> None:
        self.messages: list[FakeMessage] = []
        self.declaration_result = SimpleNamespace(message_count=depth)

    async def get(self, *, no_ack=False, fail=True, timeout=5):
        return self.messages.pop(0) if self.messages else None


class FakeExchange:
    def __init__(self, broker) -> None:
        self.broker = broker
        self.published = []

    async def publish(self, message, routing_key, mandatory=False):
        if self.broker.unroutable:
            raise aio_pika.exceptions.DeliveryError(None, None)
        self.published.append((message, routing_key, mandatory))
        self.broker.queues["linqo.probes.v1"].messages.append(FakeMessage(message.body))


class FakeChannel:
    def __init__(self, broker) -> None:
        self.broker = broker
        self.is_closed = False

    async def get_exchange(self, name, *, ensure=True):
        assert ensure is True
        assert name == "linqo.probes.v1"
        return self.broker.exchange

    async def declare_queue(self, name, *, passive=False, **unused):
        assert passive is True, "the monitor must never create queues"
        if name in self.broker.missing:
            self.is_closed = True
            raise RuntimeError("NOT_FOUND - no queue " + name)
        self.broker.declared.append(name)
        queue = self.broker.queues[name]
        return queue


class FakeConnection:
    def __init__(self, broker) -> None:
        self.broker = broker
        self.is_closed = False
        self.channel_options = None

    async def channel(self, **options):
        self.channel_options = options
        return FakeChannel(self.broker)

    async def close(self):
        self.is_closed = True


class FakeBroker:
    def __init__(self) -> None:
        self.queues = {
            "linqo.probes.v1": FakeQueue(),
            "linqo.clicks.v1": FakeQueue(3),
            "linqo.reports.v1": FakeQueue(0),
            "linqo.dead.v1": FakeQueue(7),
        }
        self.exchange = FakeExchange(self)
        self.unroutable = False
        self.missing: set[str] = set()
        self.declared: list[str] = []
        self.connections: list[FakeConnection] = []

    async def connect(self, url):
        connection = FakeConnection(self)
        self.connections.append(connection)
        return connection


@pytest.fixture
def broker(monkeypatch):
    fake = FakeBroker()
    monkeypatch.setattr(probes_module.aio_pika, "connect", fake.connect)
    return fake


def test_rabbit_round_trip_and_queue_depths(broker):
    broker.queues["linqo.probes.v1"].messages = [FakeMessage(b"old-1"), FakeMessage(b"old-2")]
    leftovers = list(broker.queues["linqo.probes.v1"].messages)
    result = observe(RabbitProbe("amqp://user:pw@rabbitmq/"))
    assert (result.status, result.error) == ("up", None)
    assert result.details == {"round_trip": True, "clicks_queued": 3, "reports_queued": 0, "dead_letters": 7}
    assert all(message.acked for message in leftovers)
    assert broker.queues["linqo.probes.v1"].messages == []
    message, routing_key, mandatory = broker.exchange.published[0]
    assert (routing_key, mandatory) == ("probe", True)
    assert message.expiration is not None
    assert broker.connections[0].channel_options == {"on_return_raises": True}
    assert "linqo.clicks.v1" in broker.declared  # a real passive declaration for every queue


def test_rabbit_reuses_the_connection_and_uses_a_fresh_id_each_time(broker):
    probe = RabbitProbe("amqp://x")
    assert observe(probe).status == "up"
    assert observe(probe).status == "up"
    assert len(broker.connections) == 1
    ids = {message.message_id for message, _, _ in broker.exchange.published}
    assert len(ids) == 2


def test_rabbit_reconnects_after_the_connection_breaks(broker):
    probe = RabbitProbe("amqp://x")
    observe(probe)
    broker.connections[0].is_closed = True
    assert observe(probe).status == "up"
    assert len(broker.connections) == 2


def test_rabbit_unroutable_probe_message_is_down_and_connection_is_replaced(broker):
    broker.unroutable = True
    probe = RabbitProbe("amqp://x")
    result = observe(probe)
    assert (result.status, result.error) == ("down", "unreachable")  # DeliveryError is an AMQP error
    assert broker.connections[0].is_closed
    broker.unroutable = False
    assert observe(probe).status == "up"
    assert len(broker.connections) == 2


def test_rabbit_missing_probe_queue_is_down(broker):
    broker.missing = {"linqo.probes.v1"}
    result = observe(RabbitProbe("amqp://x"))
    assert result.status == "down"
    assert result.details == {}


def test_rabbit_unreadable_business_queue_is_degraded_with_null_depth(broker):
    broker.missing = {"linqo.reports.v1"}
    result = observe(RabbitProbe("amqp://x"))
    assert (result.status, result.error) == ("degraded", "check_failed")
    assert result.details["round_trip"] is True
    assert result.details["clicks_queued"] == 3
    assert result.details["reports_queued"] is None


def test_rabbit_never_consumes_business_queues(broker):
    observe(RabbitProbe("amqp://x"))
    for name in ("linqo.clicks.v1", "linqo.reports.v1", "linqo.dead.v1"):
        assert broker.queues[name].messages == []


def test_rabbit_connection_failure_is_unreachable_and_hides_the_url(monkeypatch):
    async def refuse(url):
        raise ConnectionRefusedError(f"cannot reach {url}")

    monkeypatch.setattr(probes_module.aio_pika, "connect", refuse)
    result = observe(RabbitProbe("amqp://user:topsecret@rabbitmq/"))
    assert (result.status, result.error) == ("down", "unreachable")
    assert "topsecret" not in repr(result)


def test_rabbit_slow_round_trip_times_out_as_down(broker):
    async def never(self, *, no_ack=False, fail=True, timeout=5):
        await asyncio.sleep(30)

    broker.queues["linqo.probes.v1"].get = never.__get__(broker.queues["linqo.probes.v1"])
    result = observe(RabbitProbe("amqp://x"), timeout=0.2)
    assert (result.status, result.error, result.details) == ("down", "timeout", {})


# ---------------------------------------------------------------- MinIO


class FakeS3Client:
    def __init__(self, outcome=None) -> None:
        self.outcome = outcome

    async def head_bucket(self, Bucket):
        assert Bucket == "reports"
        if self.outcome:
            raise self.outcome


def s3_probe(outcome=None) -> S3Probe:
    settings = Settings(
        nginx_url="", api_1_url="", api_2_url="", worker_url="", function_url="", rabbitmq_url="",
        mongodb_monitor_uri="", s3_endpoint="http://minio:9000", s3_access_key_id="id",
        s3_secret_access_key="key", report_bucket="reports",
    )
    probe = S3Probe(settings)
    probe._client = FakeS3Client(outcome)
    return probe


def test_minio_bucket_access():
    result = observe(s3_probe())
    assert (result.status, result.error, result.details) == ("up", None, {"bucket_access": True})


def test_minio_refusing_the_bucket_is_degraded():
    error = ClientError({"Error": {"Code": "403", "Message": "denied for key"}}, "HeadBucket")
    result = observe(s3_probe(error))
    assert (result.status, result.error, result.details) == ("degraded", "check_failed", {"bucket_access": False})


def test_minio_unreachable_is_down():
    result = observe(s3_probe(EndpointConnectionError(endpoint_url="http://minio:9000")))
    assert (result.status, result.error) == ("down", "unreachable")
    assert "minio" not in repr(result)
