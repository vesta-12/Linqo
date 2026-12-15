"""Real storage smoke checks; run inside storage-check Compose service."""
import asyncio
import hashlib
import os
import uuid
import time
from pymongo import MongoClient, ReadPreference
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from aiobotocore.session import get_session
from botocore.config import Config
from botocore.exceptions import ClientError

E = os.environ

def mongo():
    with MongoClient(E['MONGODB_ADMIN_URI'], timeoutMS=10000) as admin, MongoClient(E['MONGODB_URI'], timeoutMS=10000) as app:
        status=admin.admin.command('replSetGetStatus')
        roles={m['name']:m['stateStr'] for m in status['members']}
        assert sorted(roles.values())==['PRIMARY','SECONDARY','SECONDARY'],roles
        print('Mongo members:',roles)
        db=app[E['MONGODB_DATABASE']]
        col=db.api_probes.with_options(write_concern=WriteConcern('majority',wtimeout=5000))
        key='storage-smoke-'+str(uuid.uuid4())
        try:
            with app.start_session() as s:
                with s.start_transaction(read_concern=ReadConcern('snapshot'),write_concern=WriteConcern('majority'),read_preference=ReadPreference.PRIMARY):
                    col.insert_one({'_id':key,'value':1},session=s)
                    assert col.find_one({'_id':key},session=s)['value']==1
            for host in roles:
                uri=E['MONGODB_ADMIN_URI'].split('@')[0]+'@'+host+'/admin?directConnection=true&readPreference=secondaryPreferred'
                with MongoClient(uri,timeoutMS=5000) as node:
                    replica = node[E['MONGODB_DATABASE']].api_probes.with_options(read_concern=ReadConcern('majority'))
                    for _ in range(15):
                        if replica.find_one({'_id':key}) is not None: break
                        time.sleep(1)
                    else: raise AssertionError('Replication did not reach '+host)
            assert any(i.get('unique') and list(i['key'].items())==[('code',1),('date',1)] for i in db.daily_counts.list_indexes())
            print('PASS Mongo majority transaction, all-member replication, unique index')
        finally: col.delete_one({'_id':key})

async def s3():
    session=get_session(); bucket=E['REPORT_BUCKET']; key='reports/'+str(uuid.uuid4())+'.csv'; data=b'code,clicks\nAb3dE9xZ,1\n'
    def client(user,password):
        return session.create_client('s3',endpoint_url=E['S3_ENDPOINT'],region_name='us-east-1',aws_access_key_id=E[user],aws_secret_access_key=E[password],config=Config(connect_timeout=2,read_timeout=3,retries={'total_max_attempts':1},s3={'addressing_style':'path'}))
    async with client('MINIO_ROOT_USER','MINIO_ROOT_PASSWORD') as root:
        try:
            async with client('S3_WRITER_ACCESS_KEY','S3_WRITER_SECRET_KEY') as writer:
                await writer.put_object(Bucket=bucket,Key=key,Body=data,ContentType='text/csv',Metadata={'sha256':hashlib.sha256(data).hexdigest()})
            async with client('S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY') as reader:
                response=await reader.get_object(Bucket=bucket,Key=key)
                async with response['Body'] as stream: saved=await stream.read()
                assert saved==data and response['ContentLength']==len(data) and response['ContentType']=='text/csv'
                assert response['Metadata']['sha256']==hashlib.sha256(saved).hexdigest()
                try: await reader.put_object(Bucket=bucket,Key=key,Body=data)
                except ClientError as exc: assert exc.response['ResponseMetadata']['HTTPStatusCode']==403
                else: raise AssertionError('Reader unexpectedly has write access')
            print('PASS S3 bytes, content type, size, SHA-256, read-only API account')
        finally: await root.delete_object(Bucket=bucket,Key=key)

if __name__=='__main__':
    mongo(); asyncio.run(s3())
