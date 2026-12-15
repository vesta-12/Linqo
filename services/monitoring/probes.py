"""Real probes. Each one checks one component and describes what it saw.

A probe fills a `details` dict while it works, so that facts already learned
survive when a later step times out. It either returns an Observation or
raises; `run_probe` turns every outcome into an Observation.
"""
import asyncio
import json
from contextlib import AsyncExitStack, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import aio_pika
import aiohttp
from aio_pika.exceptions import AMQPError
from aiobotocore.session import get_session
from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
)
from pymongo import AsyncMongoClient
from pymongo.errors import ConnectionFailure
from pymongo.write_concern import WriteConcern

from .config import Settings

Details = dict[str, str | int | bool | None]

MAX_BODY_BYTES = 64 * 1024
# Sub-checks give up a little before the whole probe does, so one slow
# sub-check cannot hide the results of the others.
SUB_TIMEOUT_SHARE = 0.8
APP_NAME = "linqo-monitoring"

PROBE_EXCHANGE = "linqo.probes.v1"
PROBE_QUEUE = "linqo.probes.v1"
PROBE_ROUTING_KEY = "probe"
PROBE_MESSAGE_TTL = timedelta(seconds=30)
QUEUE_DEPTH_KEYS = {
    "clicks_queued": "linqo.clicks.v1",
    "reports_queued": "linqo.reports.v1",
    "dead_letters": "linqo.dead.v1",
}

MONGO_SENTINEL_COLLECTION = "monitor_probes"
WORKER_CHECKS = ("clicks_consumer", "reports_consumer", "mongodb")


@dataclass(frozen=True)
class Observation:
    status: str  # up, degraded or down
    error: str | None
    details: Details
    cause: str | None = None  # exception class name, for the log only


class InvalidResponse(Exception):
    """A component answered, but not with what the contract says."""


class ProbeFailure(Exception):
    """A planned failure: the status and the fixed error code are already decided."""

    def __init__(self, status: str, error: str, cause: str | None = None) -> None:
        super().__init__(error)
        self.status = status
        self.error = error
        self.cause = cause


def classify_exception(exc: BaseException) -> str:
    """Map any exception to a fixed error code. The exception text is never used."""
    if isinstance(exc, (TimeoutError, ConnectTimeoutError, ReadTimeoutError)):
        return "timeout"
    if isinstance(exc, (InvalidResponse, json.JSONDecodeError, UnicodeDecodeError)):
        return "invalid_response"
    unreachable = (
        aiohttp.ClientError,
        OSError,
        ConnectionFailure,
        AMQPError,
        EndpointConnectionError,
        ConnectionClosedError,
    )
    if isinstance(exc, unreachable):
        return "unreachable"
    return "check_failed"


def to_failure(exc: Exception, status: str) -> ProbeFailure:
    return ProbeFailure(status, classify_exception(exc), type(exc).__name__)


class Probe:
    """Base class: one probe per component."""

    name = ""

    async def check(self, details: Details) -> Observation:
        raise NotImplementedError

    def status_on_timeout(self, details: Details) -> str:
        # Something already answered "true": the component works, only a later check hung.
        working = any(value is True for value in details.values())
        return "degraded" if working else "down"

    async def close(self) -> None:
        return None


async def run_probe(probe: Probe, timeout_seconds: float) -> Observation:
    """Run one check with a time limit. Never raises, except when cancelled."""
    details: Details = {}
    try:
        async with asyncio.timeout(timeout_seconds):
            return await probe.check(details)
    except TimeoutError:
        status = probe.status_on_timeout(details)
        return Observation(status, "timeout", details, "TimeoutError")
    except ProbeFailure as failure:
        return Observation(failure.status, failure.error, details, failure.cause)
    except Exception as exc:
        failure = to_failure(exc, "down")
        return Observation(failure.status, failure.error, details, failure.cause)


# ---------------------------------------------------------------- HTTP


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes

    def json_object(self) -> dict:
        data = json.loads(self.body)
        if not isinstance(data, dict):
            raise InvalidResponse("expected a JSON object")
        return data


class HttpClient:
    """One shared aiohttp session: no proxies from the environment, no redirects."""

    def __init__(self) -> None:
        self._session = aiohttp.ClientSession(trust_env=False)

    async def get(self, url: str, read_body: bool = True) -> HttpResponse:
        async with self._session.get(url, allow_redirects=False) as response:
            if not read_body:  # status only: a big page must not fail the check
                return HttpResponse(response.status, b"")
            body = bytearray()
            async for chunk in response.content.iter_chunked(8192):
                body.extend(chunk)
                if len(body) > MAX_BODY_BYTES:
                    raise InvalidResponse("response body too large")
            return HttpResponse(response.status, bytes(body))

    async def close(self) -> None:
        await self._session.close()


class NginxProbe(Probe):
    name = "nginx"

    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base_url = base_url

    async def check(self, details: Details) -> Observation:
        own_health = await self._http.get(f"{self._base_url}/nginx-healthz")
        if own_health.status != 200:
            raise ProbeFailure("down", "check_failed")
        # nginx itself answers; whether it reaches an API is not proven yet.
        details["routes_to_api"] = False
        try:
            routed = await self._http.get(f"{self._base_url}/healthz")
            alive = routed.status == 200 and routed.json_object().get("status") == "alive"
        except Exception as exc:
            raise to_failure(exc, "degraded") from exc
        if not alive:
            raise ProbeFailure("degraded", "check_failed")
        details["routes_to_api"] = True
        # The API route works, but a dead frontend container leaves `/` at 502.
        details["routes_to_frontend"] = False
        try:
            page = await self._http.get(f"{self._base_url}/", read_body=False)
        except Exception as exc:
            raise to_failure(exc, "degraded") from exc
        if page.status != 200:
            raise ProbeFailure("degraded", "check_failed")
        details["routes_to_frontend"] = True
        return Observation("up", None, details)

    def status_on_timeout(self, details: Details) -> str:
        # The shared probe budget may run out in any of the three requests.
        return "degraded" if "routes_to_api" in details else "down"


class ServiceProbe(Probe):
    """Components with /healthz and /readyz: the APIs and the report generator."""

    def __init__(self, http: HttpClient, name: str, base_url: str) -> None:
        self.name = name
        self._http = http
        self._base_url = base_url

    async def check(self, details: Details) -> Observation:
        # /readyz can be slow (it does a broker round trip), so both run together.
        alive, ready = await asyncio.gather(
            self._check_alive(details),
            self._check_ready(details),
            return_exceptions=True,
        )
        if isinstance(alive, BaseException):
            details["alive"] = False
            raise alive
        if isinstance(ready, ProbeFailure):
            raise ready
        if isinstance(ready, Exception):
            raise to_failure(ready, "degraded") from ready
        if isinstance(ready, BaseException):
            raise ready
        return Observation("up", None, details)

    async def _check_alive(self, details: Details) -> None:
        response = await self._http.get(f"{self._base_url}/healthz")
        if response.status != 200:
            raise ProbeFailure("down", "check_failed")
        self._validate_alive_body(response.json_object())
        details["alive"] = True

    def _validate_alive_body(self, body: dict) -> None:
        if body.get("status") != "alive":
            raise InvalidResponse("unexpected liveness body")

    async def _check_ready(self, details: Details) -> None:
        response = await self._http.get(f"{self._base_url}/readyz")
        if response.status == 200:
            if response.json_object().get("status") != "ready":
                raise InvalidResponse("unexpected readiness body")
            details["ready"] = True
            return
        details["ready"] = False
        if response.status == 503:
            raise ProbeFailure("degraded", "not_ready")
        raise ProbeFailure("degraded", "check_failed")


class ApiProbe(ServiceProbe):
    def _validate_alive_body(self, body: dict) -> None:
        # served_by proves that the URL reaches the replica we think it does.
        if body.get("status") != "alive" or body.get("served_by") != self.name:
            raise InvalidResponse("unexpected liveness body")


class WorkerProbe(ServiceProbe):
    """The worker reports its own sub-checks in the readiness body."""

    def __init__(self, http: HttpClient, base_url: str) -> None:
        super().__init__(http, "worker", base_url)

    async def _check_ready(self, details: Details) -> None:
        response = await self._http.get(f"{self._base_url}/readyz")
        if response.status not in (200, 503):
            raise ProbeFailure("degraded", "check_failed")
        is_ready = response.status == 200
        body = response.json_object()
        checks = body.get("checks")
        valid = (
            isinstance(checks, dict)
            and all(isinstance(checks.get(key), bool) for key in WORKER_CHECKS)
            and body.get("status") == ("ready" if is_ready else "not_ready")
            and all(checks[key] for key in WORKER_CHECKS) == is_ready
        )
        if not valid:
            raise InvalidResponse("unexpected readiness body")
        for key in WORKER_CHECKS:
            details[key] = checks[key]
        if not is_ready:
            raise ProbeFailure("degraded", "not_ready")


# ---------------------------------------------------------------- RabbitMQ


class RabbitProbe(Probe):
    name = "rabbitmq"

    def __init__(self, url: str) -> None:
        self._url = url
        self._connection = None
        self._channel = None

    async def check(self, details: Details) -> Observation:
        try:
            channel = await self._open_channel()
            await self._round_trip(channel)
            details["round_trip"] = True
            await self._read_queue_depths(channel, details)
        except BaseException:
            # The channel may be half-used or closed by the broker: start fresh next time.
            await self._drop_connection()
            raise
        if any(details[key] is None for key in QUEUE_DEPTH_KEYS):
            await self._drop_connection()
            raise ProbeFailure("degraded", "check_failed")
        return Observation("up", None, details)

    async def _open_channel(self):
        connection_ok = self._connection is not None and not self._connection.is_closed
        channel_ok = self._channel is not None and not self._channel.is_closed
        if connection_ok and channel_ok:
            return self._channel
        await self._drop_connection()
        self._connection = await aio_pika.connect(self._url)
        # Publisher confirms are on by default; on_return_raises makes an unroutable
        # mandatory message raise instead of only being logged.
        self._channel = await self._connection.channel(on_return_raises=True)
        return self._channel

    async def _round_trip(self, channel) -> None:
        # Passive: never create or change anything, only check it exists.
        exchange = await channel.get_exchange(PROBE_EXCHANGE, ensure=True)
        queue = await channel.declare_queue(PROBE_QUEUE, passive=True)
        probe_id = uuid4().hex
        message = aio_pika.Message(
            body=probe_id.encode(),
            message_id=probe_id,
            expiration=PROBE_MESSAGE_TTL,
            delivery_mode=aio_pika.DeliveryMode.NOT_PERSISTENT,
        )
        # mandatory + confirms: an unroutable message raises instead of vanishing.
        await exchange.publish(message, routing_key=PROBE_ROUTING_KEY, mandatory=True)
        await self._read_back(queue, probe_id.encode())

    async def _read_back(self, queue, expected_body: bytes) -> None:
        while True:
            message = await queue.get(no_ack=False, fail=False)
            if message is None:
                await asyncio.sleep(0.02)
                continue
            await message.ack()  # our own message and older leftovers are both discarded
            if message.body == expected_body:
                return

    async def _read_queue_depths(self, channel, details: Details) -> None:
        for key, queue_name in QUEUE_DEPTH_KEYS.items():
            try:
                # A new passive declaration each time: a cached queue object would keep an old count.
                queue = await channel.declare_queue(queue_name, passive=True)
                details[key] = queue.declaration_result.message_count
            except Exception:
                details[key] = None

    async def _drop_connection(self) -> None:
        connection = self._connection
        self._connection = None
        self._channel = None
        if connection is None:
            return
        with suppress(Exception):
            async with asyncio.timeout(1):
                await connection.close()

    async def close(self) -> None:
        await self._drop_connection()


# ---------------------------------------------------------------- MongoDB


def short_host_name(host: str) -> str:
    return host.split(":")[0]


def role_from_hello(hello: dict) -> str:
    if hello.get("isWritablePrimary"):
        return "primary"
    if hello.get("secondary"):
        return "secondary"
    return "other"


class MongoProbe(Probe):
    """A majority write through the monitor account plus a `hello` to every member."""

    name = "mongodb"

    def __init__(self, uri: str, database: str, hosts: tuple[str, ...], probe_timeout: float) -> None:
        self._sub_timeout = probe_timeout * SUB_TIMEOUT_SHARE
        timeout_ms = int(self._sub_timeout * 1000)
        options = {
            "appname": APP_NAME,
            "serverSelectionTimeoutMS": timeout_ms,
            "connectTimeoutMS": timeout_ms,
        }
        self._writer = AsyncMongoClient(uri, **options)
        collection = self._writer[database][MONGO_SENTINEL_COLLECTION]
        self._sentinels = collection.with_options(write_concern=WriteConcern(w="majority"))
        # No credentials: `hello` is allowed without authentication.
        self._members = {
            short_host_name(host): AsyncMongoClient(host, directConnection=True, **options)
            for host in hosts
        }

    async def check(self, details: Details) -> Observation:
        write_failure, *_ = await asyncio.gather(
            self._write_sentinel(details),
            *(self._read_role(name, client, details) for name, client in self._members.items()),
        )
        roles = {name: details[name] for name in self._members}
        details["primary"] = next((name for name, role in roles.items() if role == "primary"), None)
        if write_failure is not None:
            raise to_failure(write_failure, "down")
        values = list(roles.values())
        one_primary_rest_secondary = values.count("primary") == 1 and values.count("secondary") == len(values) - 1
        if not one_primary_rest_secondary:
            raise ProbeFailure("degraded", "check_failed")
        return Observation("up", None, details)

    async def _write_sentinel(self, details: Details) -> Exception | None:
        try:
            async with asyncio.timeout(self._sub_timeout):
                await self._sentinels.update_one(
                    {"_id": "monitor"},
                    {"$set": {"checked_at": datetime.now(UTC)}},
                    upsert=True,
                )
        except Exception as exc:
            details["majority_write"] = False
            return exc
        details["majority_write"] = True
        return None

    async def _read_role(self, name: str, client: AsyncMongoClient, details: Details) -> None:
        try:
            async with asyncio.timeout(self._sub_timeout):
                hello = await client.admin.command("hello")
            details[name] = role_from_hello(hello)
        except Exception:
            details[name] = "unreachable"

    async def close(self) -> None:
        for client in (self._writer, *self._members.values()):
            with suppress(Exception):
                await client.close()


# ---------------------------------------------------------------- MinIO


class S3Probe(Probe):
    """Read-only head_bucket on the report bucket."""

    name = "minio"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._stack = AsyncExitStack()
        self._client = None

    async def check(self, details: Details) -> Observation:
        client = await self._open_client()
        try:
            await client.head_bucket(Bucket=self._settings.report_bucket)
        except ClientError as exc:
            # The store answered but refused: it works, the bucket check failed.
            details["bucket_access"] = False
            raise ProbeFailure("degraded", "check_failed", type(exc).__name__) from exc
        details["bucket_access"] = True
        return Observation("up", None, details)

    async def _open_client(self):
        if self._client is None:
            timeout = self._settings.probe_timeout_seconds
            config = Config(
                connect_timeout=timeout,
                read_timeout=timeout,
                retries={"total_max_attempts": 1},
                s3={"addressing_style": "path"},
                proxies={},
            )
            self._client = await self._stack.enter_async_context(
                get_session().create_client(
                    "s3",
                    endpoint_url=self._settings.s3_endpoint,
                    region_name=self._settings.s3_region,
                    aws_access_key_id=self._settings.s3_access_key_id,
                    aws_secret_access_key=self._settings.s3_secret_access_key,
                    config=config,
                )
            )
        return self._client

    async def close(self) -> None:
        with suppress(Exception):
            await self._stack.aclose()


def build_probes(settings: Settings, http: HttpClient) -> list[Probe]:
    """All eight probes, in the order the status response lists them."""
    return [
        NginxProbe(http, settings.nginx_url),
        ApiProbe(http, "api-1", settings.api_1_url),
        ApiProbe(http, "api-2", settings.api_2_url),
        RabbitProbe(settings.rabbitmq_url),
        MongoProbe(
            settings.mongodb_monitor_uri,
            settings.mongodb_database,
            settings.mongodb_members,
            settings.probe_timeout_seconds,
        ),
        WorkerProbe(http, settings.worker_url),
        ServiceProbe(http, "report-generator", settings.function_url),
        S3Probe(settings),
    ]
