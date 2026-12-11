"""Create ignored local storage credentials once; never print secret values."""
import os
import secrets
import subprocess
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]

def main():
    os.chdir(ROOT)
    target = Path('.env.storage')
    if target.exists():
        print('Existing .env.storage preserved.')
        return
    if subprocess.run(['git','check-ignore','--no-index','-q',str(target)]).returncode or subprocess.check_output(['git','ls-files','--',str(target)]).strip():
        raise SystemExit('Storage credentials must be ignored and untracked')
    broker = dict(line.split('=',1) for line in Path('.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
    values = {k: secrets.token_hex(24) for k in ('MONGO_ROOT_PASSWORD','MONGO_API_PASSWORD','MONGO_WORKER_PASSWORD','MINIO_ROOT_PASSWORD','S3_SECRET_ACCESS_KEY','S3_WRITER_SECRET_KEY')}
    values.update(MONGO_ROOT_USER='linqo_admin', MONGO_REPLICA_KEY=secrets.token_hex(48), MINIO_ROOT_USER='linqo_admin', S3_ACCESS_KEY_ID='linqo_reader', S3_WRITER_ACCESS_KEY='linqo_writer', MONGODB_DATABASE='linqo', REPORT_BUCKET='linqo-reports', S3_ENDPOINT='http://minio:9000', S3_REGION='us-east-1')
    hosts='mongo1:27017,mongo2:27017,mongo3:27017'
    def uri(user,pwd,db):
        return f'mongodb://{quote(user,safe="")}:{quote(pwd,safe="")}@{hosts}/{db}?replicaSet=linqo-rs&authSource={db}&w=majority&serverSelectionTimeoutMS=5000'
    values['MONGODB_URI']=uri('linqo_api',values['MONGO_API_PASSWORD'],'linqo')
    values['MONGODB_WORKER_URI']=uri('linqo_worker',values['MONGO_WORKER_PASSWORD'],'linqo')
    values['MONGODB_ADMIN_URI']=uri('linqo_admin',values['MONGO_ROOT_PASSWORD'],'admin')
    values['MONGODB_INDEX_URI']=values['MONGODB_URI']
    values['RABBITMQ_URL']='amqp://{}:{}@rabbitmq:5672/{}'.format(*(quote(broker[k],safe='') for k in ('RABBITMQ_DEFAULT_USER','RABBITMQ_DEFAULT_PASS','RABBITMQ_DEFAULT_VHOST')))
    with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:
        out.write(''.join(f'{k}={v}\n' for k,v in values.items()))
    print('Created ignored .env.storage (0600).')

if __name__=='__main__': main()
