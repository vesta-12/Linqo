"""Local event-driven function HTTP adapter and private object storage."""
import asyncio
import json
import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from aiobotocore.session import get_session
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from worker.events import InvalidEvent, UUID4, matches
from .handler import parse, render, MAX_BODY

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
# Shared: a new session reloads the S3 model files and blocks the event loop.
session = get_session()


def storage():
    return session.create_client('s3', endpoint_url=os.environ['S3_ENDPOINT'], region_name=os.environ.get('S3_REGION','us-east-1'), aws_access_key_id=os.environ['S3_WRITER_ACCESS_KEY'], aws_secret_access_key=os.environ['S3_WRITER_SECRET_KEY'], config=Config(connect_timeout=2,read_timeout=3,retries={'total_max_attempts':1},s3={'addressing_style':'path'},proxies={}))


def failure(job, code, retryable, status):
    if not matches(UUID4, job):
        return JSONResponse({'error':code},status_code=status)
    return JSONResponse({'schema_version':'1.0','job_id':job,'status':'failed','error':{'code':code,'message':'Report generation failed.','retryable':retryable}},status_code=status)


async def put_immutable(s3, bucket, data, result):
    """Atomic create-only write; verify an existing object on a replay."""
    key = result['object_key']
    metadata = {'sha256': result['sha256'], 'snapshot_hash': result['snapshot_hash']}
    try:
        await s3.put_object(Bucket=bucket, Key=key, Body=data,
                            ContentType='text/csv', Metadata=metadata, IfNoneMatch='*')
        return
    except ClientError as exc:
        # 409 is an ambiguous concurrent operation: retry the invocation.
        # Never fall back to an unconditional PUT.
        if exc.response.get('ResponseMetadata', {}).get('HTTPStatusCode') != 412:
            raise
    obj = await s3.get_object(Bucket=bucket, Key=key)
    async with obj['Body'] as stream:
        if (obj.get('ContentLength') != len(data) or obj.get('ContentType') != 'text/csv'
                or any(obj.get('Metadata', {}).get(k) != v for k, v in metadata.items())):
            raise InvalidEvent('existing object conflicts with invocation')
        offset = 0
        while chunk := await stream.read(65536):
            if chunk != data[offset:offset + len(chunk)]:
                raise InvalidEvent('existing object bytes conflict')
            offset += len(chunk)
        if offset != len(data):
            raise InvalidEvent('existing object size conflict')


@app.get('/healthz')
async def health():
    return {'status':'alive'}


@app.get('/readyz')
async def ready():
    try:
        async with asyncio.timeout(5), storage() as s3:
            await s3.head_bucket(Bucket=os.environ['REPORT_BUCKET'])
    except Exception:
        return JSONResponse({'status':'unavailable'},status_code=503)
    return {'status':'ready'}


@app.post('/invoke')
async def invoke(request: Request):
    job = None
    try:
        if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/json':
            raise InvalidEvent('content type')
        body = bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>MAX_BODY:
                raise InvalidEvent('body size')
            body.extend(chunk)
        try:
            candidate = json.loads(body)
            if isinstance(candidate,dict): job = candidate.get('event_id')
        except (ValueError,UnicodeError,RecursionError):
            pass
        event = parse(body)
        job = event['event_id']
        data, result = render(event)
    except InvalidEvent:
        return failure(job,'INVALID_EVENT',False,422)
    try:
        async with asyncio.timeout(12), storage() as s3:
            await put_immutable(s3, os.environ['REPORT_BUCKET'], data, result)
    except InvalidEvent:
        return failure(job,'INVALID_EVENT',False,422)
    except (BotoCoreError,ClientError,TimeoutError):
        return failure(job,'OBJECT_STORE_UNAVAILABLE',True,503)
    except Exception:
        return failure(job,'INTERNAL_ERROR',True,500)
    return result
