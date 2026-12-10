"""Confirmed, bounded AMQP publishing; topology follows messages.md revision 5a995db."""
import asyncio
import json
from typing import Protocol

import aio_pika
from pamqp.commands import Basic

from .schemas import ClickEvent
from .report_schemas import ReportRequested

EVENT_EXCHANGE = "linqo.events.v1"
CLICK_QUEUE = "linqo.clicks.v1"
CLICK_KEY = "click.recorded"

class PublicationUnavailable(Exception):
    pass

class ClickPublisher(Protocol):
    async def publish(self, event: ClickEvent) -> None: ...
    async def publish_report(self, event: ReportRequested) -> None: ...

async def declare_topology(url: str, timeout: float = 2):
    connection = None
    try:
        async with asyncio.timeout(timeout):
            connection = await aio_pika.connect(url, timeout=timeout)
            channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
            events = await channel.declare_exchange(EVENT_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)
            for queue_name, key in [(CLICK_QUEUE,CLICK_KEY),("linqo.reports.v1","report.requested")]:
                queue = await channel.declare_queue(queue_name, durable=True, auto_delete=False, arguments={"x-queue-type":"classic"})
                await queue.bind(events, routing_key=key)
            dead = await channel.declare_exchange("linqo.dead.v1", aio_pika.ExchangeType.DIRECT, durable=True)
            queue = await channel.declare_queue("linqo.dead.v1", durable=True, auto_delete=False, arguments={"x-queue-type":"classic"})
            for key in ["invalid","conflict","retry_exhausted"]:
                await queue.bind(dead, routing_key=key)
            probes = await channel.declare_exchange("linqo.probes.v1", aio_pika.ExchangeType.DIRECT, durable=True)
            queue = await channel.declare_queue("linqo.probes.v1", durable=True, auto_delete=False, arguments={"x-queue-type":"classic"})
            await queue.bind(probes, routing_key="probe")
    finally:
        if connection is not None:
            try:
                async with asyncio.timeout(0.2):
                    await connection.close()
            except Exception:
                pass

class RabbitClickPublisher:
    def __init__(self, settings):
        self.url = settings.rabbitmq_url.get_secret_value()
        self.timeout = settings.publisher_timeout

    async def ready(self):
        connection = None
        try:
            async with asyncio.timeout(self.timeout):
                connection = await aio_pika.connect(self.url,timeout=self.timeout)
                channel = await connection.channel(publisher_confirms=True,on_return_raises=True)
                await channel.get_exchange(EVENT_EXCHANGE,ensure=True)
                for name in [CLICK_QUEUE,'linqo.reports.v1']:
                    await channel.get_queue(name,ensure=True)
                # A private ephemeral round trip, isolated from business and C's shared probe queue.
                queue = await channel.declare_queue('',exclusive=True,auto_delete=True)
                confirmation = await channel.default_exchange.publish(aio_pika.Message(b'api-readiness',delivery_mode=2),
                    routing_key=queue.name,mandatory=True,timeout=self.timeout)
                if not isinstance(confirmation,Basic.Ack):
                    return False
                message = await queue.get(timeout=self.timeout)
                if message is None:
                    return False
                await message.ack()
                return message.body == b'api-readiness'
        finally:
            if connection is not None:
                try:
                    async with asyncio.timeout(.2):
                        await connection.close()
                except Exception:
                    pass

    async def publish(self, event: ClickEvent):
        await self._publish(event, CLICK_KEY)

    async def publish_report(self, event: ReportRequested):
        await self._publish(event, "report.requested")

    async def _publish(self, event, routing_key):
        connection = None
        try:
            async with asyncio.timeout(self.timeout):
                connection = await aio_pika.connect(self.url, timeout=self.timeout)
                channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
                exchange = await channel.get_exchange(EVENT_EXCHANGE, ensure=False)
                message = aio_pika.Message(json.dumps(event.model_dump(),separators=(",",":")).encode(),
                    content_type="application/json", delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    message_id=event.event_id, correlation_id=event.correlation_id)
                confirmation = await exchange.publish(message, routing_key=routing_key, mandatory=True, timeout=self.timeout)
                if not isinstance(confirmation, Basic.Ack):
                    raise PublicationUnavailable()
        except Exception:
            raise PublicationUnavailable() from None
        finally:
            if connection is not None:
                try:
                    async with asyncio.timeout(0.2):
                        await connection.close()
                except Exception:
                    pass
