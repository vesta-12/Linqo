"""Manual ACK consumer with confirmed quarantine and bounded reconnects."""
import asyncio
import json
import os
import signal
from datetime import datetime, timezone
import aio_pika
from pamqp.commands import Basic
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from .clicks import ClickStore, Retryable
from .events import Conflict, InvalidEvent, validate_click, UUID4, matches
from .health import ConsumerFlag, HealthServer, HealthState, MongoProbe

QUEUE = 'linqo.clicks.v1'
DEAD = 'linqo.dead.v1'

class StorageOutage(RuntimeError):
    """MongoDB has no writable primary: leave the delivery unacked instead of dead-lettering it."""

def log(outcome, event_id=None, **fields):
    print(json.dumps({'component':'analytics-worker','outcome':outcome,'event_id':event_id if matches(UUID4,event_id) else None,**fields}),flush=True)

async def handle(message, store, dead):
    event_id = message.message_id
    reason = None
    attempts = 0
    try:
        event = validate_click(message.body,message_id=event_id,correlation_id=message.correlation_id,content_type=message.content_type,delivery_mode=message.delivery_mode,routing_key=message.routing_key)
    except InvalidEvent:
        reason = 'invalid'
    else:
        for attempts in range(1,4):
            try:
                outcome = await asyncio.to_thread(store.process,event)
            except InvalidEvent:
                reason = 'invalid'; break
            except Conflict:
                reason = 'conflict'; break
            except (Retryable, PyMongoError):
                log('retry',event_id,attempt=attempts)
                if not await asyncio.to_thread(store.available):
                    raise StorageOutage()  # an outage is not a poison message
                if attempts < 3:
                    await asyncio.sleep(attempts)
                else:
                    reason = 'retry_exhausted'
            else:
                await message.ack()
                log(outcome,event_id,attempt=attempts)
                return
    confirmation = await dead.publish(aio_pika.Message(message.body,delivery_mode=2,content_type='application/json',message_id=event_id,correlation_id=message.correlation_id,headers={'linqo_reason':reason,'linqo_attempts':attempts,'linqo_failed_at':datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),'linqo_original_routing_key':message.routing_key}),routing_key=reason,mandatory=True,timeout=5)
    if not isinstance(confirmation,Basic.Ack):
        raise RuntimeError('quarantine confirmation missing')
    await message.ack()
    log('quarantined',event_id,reason=reason,attempt=attempts)

async def pause(stop, delay):
    try:
        await asyncio.wait_for(stop.wait(),timeout=delay)
    except asyncio.TimeoutError:
        pass

async def consume(store, stop, queue_name=QUEUE, prefetch=10, handler=handle, logger=log, flag=None):
    if flag is None:
        flag = ConsumerFlag()
    delay = 1
    outage = False  # after a storage outage the backoff keeps growing until a message is handled
    while not stop.is_set():
        connection = None
        try:
            connection = await aio_pika.connect(os.environ['RABBITMQ_URL'],timeout=10)
            channel = await connection.channel(publisher_confirms=True,on_return_raises=True)
            await channel.set_qos(prefetch_count=prefetch)
            queue = await channel.get_queue(queue_name,ensure=True)
            dead = await channel.get_exchange(DEAD,ensure=True)
            logger('connected')
            if not outage:
                delay = 1
            async with queue.iterator() as iterator:
                flag.set_up(connection)
                while not stop.is_set():
                    incoming = asyncio.create_task(iterator.__anext__())
                    stopping = asyncio.create_task(stop.wait())
                    done, pending = await asyncio.wait({incoming, stopping},return_when=asyncio.FIRST_COMPLETED)
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending,return_exceptions=True)
                    if stopping in done:
                        if incoming in done:
                            incoming.result()  # unacked delivery is returned on close
                        break
                    message = incoming.result()
                    await handler(message,store,dead)
                    outage = False; delay = 1
        except StorageOutage:
            outage = True
            logger('storage_outage')
        except Exception as exc:
            logger('connection_or_delivery_failure',error_type=type(exc).__name__)
        finally:
            flag.set_down()
            if connection is not None:
                try:
                    await asyncio.wait_for(connection.close(),timeout=5)
                except Exception:
                    pass
        if not stop.is_set():
            await pause(stop,delay)
            delay = min(delay*2,15)

async def main():
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM,signal.SIGINT):
        loop.add_signal_handler(sig,stop.set)
    with MongoClient(os.environ['MONGODB_WORKER_URI'],timeoutMS=15000) as client:
        database = os.environ.get('MONGODB_DATABASE','linqo')
        clicks = ClickStore(client,database)
        health = HealthState()
        server = await HealthServer(health,MongoProbe(client)).start()
        try:
            if not os.environ.get('REPORT_FUNCTION_URL'):
                await consume(clicks,stop,flag=health.clicks)
            else:
                from .report_store import ReportStore
                from .report_consumer import handle_report, reconcile, log as report_log, QUEUE as report_queue
                reports = ReportStore(client,database)
                await asyncio.gather(consume(clicks,stop,flag=health.clicks), consume(reports,stop,report_queue,1,handle_report,report_log,flag=health.reports), reconcile(reports,stop))
        finally:
            await server.aclose()

if __name__ == '__main__':
    asyncio.run(main())
