"""Report delivery, fenced processing, object verification and reconciliation."""
import asyncio
import csv
import hashlib
import io
import json
import os
import urllib.request
from urllib.error import HTTPError
import aio_pika
from aiobotocore.session import get_session
from botocore.config import Config
from pymongo.errors import PyMongoError
from pamqp.commands import Basic
from .events import Conflict, InvalidEvent, UUID4, matches, canonical
from .report_events import validate_report, validate_requested
from .report_store import LeaseLost, ReportFailure, now, utc

QUEUE = 'linqo.reports.v1'
MAX_CSV = 4 * 1024 * 1024
RETRY_DELAYS = (1, 5, 15, 30, 60)  # seconds after each failed attempt; one more attempt than delays
session = get_session()  # shared: a session per call reloads botocore models and blocks the loop


def log(outcome, event_id=None, **fields):
    print(json.dumps({'component':'report-worker','outcome':outcome,'event_id':event_id if matches(UUID4,event_id) else None,**fields}),flush=True)


def expected_bytes(event, snapshot):
    out = io.StringIO(newline='')
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['job_id','code','snapshot_at','date','clicks','total_clicks'])
    for row in snapshot['daily_clicks'] or [{'date':'','clicks':0}]:
        writer.writerow([event['event_id'],snapshot['code'],snapshot['snapshot_at'],row['date'],row['clicks'],snapshot['total_clicks']])
    return out.getvalue().encode()


def call_function(event, snapshot, hashed):
    invocation = {**event,'event_type':'report.generate','payload':{'job_id':event['event_id'],'format':'csv','snapshot':snapshot,'snapshot_hash':hashed}}
    request = urllib.request.Request(os.environ['REPORT_FUNCTION_URL'],data=canonical(invocation),headers={'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=15) as response:
            if response.status != 200:
                raise RuntimeError('unexpected function status')
            raw = response.read(16385)
    except HTTPError as error:
        if error.code == 422:
            raise ReportFailure('function rejected invocation') from None
        raise RuntimeError('function unavailable') from None
    if len(raw)>16384:
        raise RuntimeError('oversized result')
    result = json.loads(raw)
    data = expected_bytes(event,snapshot)
    expected = {'schema_version':'1.0','job_id':event['event_id'],'status':'completed','object_key':f"reports/{event['event_id']}.csv",'content_type':'text/csv','size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'snapshot_hash':hashed}
    if not isinstance(result,dict) or type(result.get('size_bytes')) is not int or result != expected or not 1<=len(data)<=MAX_CSV:
        raise RuntimeError('function result mismatch')
    return result, data


async def invoke_verified(event,snapshot,hashed):
    async with asyncio.timeout(20):
        result,data = await asyncio.to_thread(call_function,event,snapshot,hashed)
    async with asyncio.timeout(10):
        config = Config(connect_timeout=2,read_timeout=3,retries={'total_max_attempts':1},s3={'addressing_style':'path'},proxies={})
        async with session.create_client('s3',endpoint_url=os.environ['S3_ENDPOINT'],region_name=os.environ.get('S3_REGION','us-east-1'),aws_access_key_id=os.environ['S3_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['S3_SECRET_ACCESS_KEY'],config=config) as s3:
            obj = await s3.get_object(Bucket=os.environ['REPORT_BUCKET'],Key=result['object_key'])
            async with obj['Body'] as stream:
                if obj['ContentLength']!=len(data) or obj.get('ContentType')!='text/csv':
                    raise RuntimeError('object metadata mismatch')
                chunks, size = [], 0
                while chunk := await stream.read(65536):
                    size += len(chunk)
                    if size > len(data):
                        raise RuntimeError('object size mismatch')
                    chunks.append(chunk)
                actual = b''.join(chunks)
                if actual != data or hashlib.sha256(actual).hexdigest()!=result['sha256']:
                    raise RuntimeError('object bytes mismatch')
    return result


async def quarantine(message,dead,reason,attempts):
    confirm = await dead.publish(aio_pika.Message(message.body,delivery_mode=2,content_type='application/json',message_id=message.message_id,correlation_id=message.correlation_id,headers={'linqo_reason':reason,'linqo_attempts':attempts,'linqo_failed_at':utc(now()),'linqo_original_routing_key':message.routing_key}),routing_key=reason,mandatory=True,timeout=5)
    if not isinstance(confirm,Basic.Ack):
        raise RuntimeError('report quarantine not confirmed')
    await message.ack()
    log('quarantined',message.message_id,reason=reason,attempt=attempts)


async def renew_loop(store,key,token):
    wait = 20
    while True:
        await asyncio.sleep(wait)
        try:
            await asyncio.to_thread(store.renew,key,token)
        except PyMongoError as exc:
            # A MongoDB blip must not abandon a healthy claim; LeaseLost stays fatal (the fence blocks late writes).
            log('lease_renew_failure',key,error_type=type(exc).__name__)
            wait = 2
            continue
        wait = 20
        log('lease_renewed',key)


async def process_claim(store,event,token):
    key = event['event_id']
    for attempt in range(1,len(RETRY_DELAYS)+2):
        try:
            await asyncio.to_thread(store.record_attempt,key,token)
            snapshot,hashed = await asyncio.to_thread(store.freeze,key,token)
            verified = await invoke_verified(event,snapshot,hashed)
            await asyncio.to_thread(store.complete,key,token,verified)
            return 'completed',attempt
        except LeaseLost:
            raise
        except (ReportFailure,InvalidEvent):
            await asyncio.to_thread(store.fail,key,token,'REPORT_PROCESSING_FAILED')
            return 'failed',attempt
        except Exception as exc:
            log('retry',key,attempt=attempt,error_type=type(exc).__name__)
            if attempt<=len(RETRY_DELAYS):
                await asyncio.sleep(RETRY_DELAYS[attempt-1])
            else:
                # If MongoDB is unavailable this raises; the delivery remains unacked.
                await asyncio.to_thread(store.fail,key,token,'REPORT_RETRY_EXHAUSTED')
                return 'retry_exhausted',attempt


async def handle_report(message,store,dead):
    key = message.message_id
    try:
        event = validate_report(message.body,message_id=key,correlation_id=message.correlation_id,content_type=message.content_type,delivery_mode=message.delivery_mode,routing_key=message.routing_key)
    except InvalidEvent:
        return await quarantine(message,dead,'invalid',0)
    while True:
        try:
            state,job = await asyncio.to_thread(store.claim,event)
        except Conflict:
            return await quarantine(message,dead,'conflict',0)
        if state=='terminal':
            if job.get('error',{}).get('code')=='REPORT_RETRY_EXHAUSTED':
                # Recover the crash window between durable failure and confirmed DLQ transfer.
                attempts = job.get('processing_attempts')
                return await quarantine(message,dead,'retry_exhausted',attempts if type(attempts) is int and attempts>0 else len(RETRY_DELAYS)+1)
            await message.ack()
            log('terminal_duplicate',key,status=job['status'])
            return
        if state=='claimed':
            break
        await asyncio.sleep(2)
    token = job['lease_token']
    log('claimed',key)
    processing = asyncio.create_task(process_claim(store,event,token))
    renewal = asyncio.create_task(renew_loop(store,key,token))
    try:
        done,_ = await asyncio.wait({processing,renewal},return_when=asyncio.FIRST_COMPLETED)
        if processing not in done:
            renewal.result()
            raise LeaseLost()
        outcome,attempt = processing.result()
    finally:
        for task in (processing,renewal):
            if not task.done(): task.cancel()
        await asyncio.gather(processing,renewal,return_exceptions=True)
    if outcome=='retry_exhausted':
        return await quarantine(message,dead,'retry_exhausted',attempt)
    await message.ack()
    log(outcome,key,attempt=attempt)


async def reconcile(store,stop):
    while not stop.is_set():
        connection = None
        try:
            recovered = await asyncio.to_thread(store.recover_expired)
            if recovered: log('leases_recovered',count=recovered)
            events = await asyncio.to_thread(store.pending_events)
            if events:
                connection = await aio_pika.connect(os.environ['RABBITMQ_URL'],timeout=10)
                channel = await connection.channel(publisher_confirms=True,on_return_raises=True)
                exchange = await channel.get_exchange('linqo.events.v1',ensure=True)
                for event in events:
                    try: validate_requested(event)
                    except InvalidEvent:
                        log('invalid_stored_event'); continue
                    ack = await exchange.publish(aio_pika.Message(canonical(event),content_type='application/json',delivery_mode=2,message_id=event['event_id'],correlation_id=event['correlation_id']),routing_key='report.requested',mandatory=True,timeout=5)
                    if not isinstance(ack,Basic.Ack): raise RuntimeError('reconciliation confirm missing')
                    await asyncio.to_thread(store.mark_republished,event['event_id'])
                    log('republished',event['event_id'])
        except Exception as exc:
            log('reconcile_failure',error_type=type(exc).__name__)
        finally:
            if connection is not None:
                try: await asyncio.wait_for(connection.close(),5)
                except Exception: pass
        try: await asyncio.wait_for(stop.wait(),10)
        except TimeoutError: pass
