"""Create ignored local storage credentials once; never print secret values."""
import os
import secrets
import subprocess
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MONITOR_KEYS = ('MONGO_MONITOR_PASSWORD','MONGODB_MONITOR_URI')
HOSTS = 'mongo1:27017,mongo2:27017,mongo3:27017'

def mongo_uri(user,pwd,db,hosts=HOSTS):
    return f'mongodb://{quote(user,safe="")}:{quote(pwd,safe="")}@{hosts}/{db}?replicaSet=linqo-rs&authSource={db}&w=majority&serverSelectionTimeoutMS=5000'

def parse_env(text):
    return dict(line.split('=',1) for line in text.splitlines() if '=' in line and not line.startswith('#'))

def monitor_uri(password,worker_uri=None):
    """Same shape as the worker URI (hosts, database, options); only the user differs."""
    if worker_uri and '@' in worker_uri:
        scheme,rest = worker_uri.split('://',1)
        return f'{scheme}://{quote("linqo_monitor",safe="")}:{quote(password,safe="")}@{rest.rsplit("@",1)[1]}'
    return mongo_uri('linqo_monitor',password,'linqo')

def password_from_uri(uri):
    parsed = urlsplit(uri or '')
    return unquote(parsed.password) if parsed.password else None

def missing_monitor_lines(existing):
    """Lines to append to an existing env file; empty when both names already have values."""
    password = existing.get('MONGO_MONITOR_PASSWORD') or password_from_uri(existing.get('MONGODB_MONITOR_URI')) or secrets.token_hex(24)
    lines = []
    if not existing.get('MONGO_MONITOR_PASSWORD'):
        lines.append(f'MONGO_MONITOR_PASSWORD={password}')
    if not existing.get('MONGODB_MONITOR_URI'):
        lines.append(f'MONGODB_MONITOR_URI={monitor_uri(password,existing.get("MONGODB_WORKER_URI"))}')
    return lines

def top_up(target):
    """Append only missing monitoring variables; every existing byte stays untouched."""
    data = target.read_bytes()
    lines = missing_monitor_lines(parse_env(data.decode()))
    if not lines:
        return False
    eol = b'\r\n' if b'\r\n' in data else b'\n'
    prefix = b'' if not data or data.endswith(b'\n') else eol
    with open(target,'ab') as out:
        out.write(prefix + eol.join(line.encode() for line in lines) + eol)
    return True

def main():
    os.chdir(ROOT)
    target = Path('.env.storage')
    if target.exists():
        print('Existing .env.storage preserved; monitoring credentials added.' if top_up(target) else 'Existing .env.storage preserved.')
        return
    if subprocess.run(['git','check-ignore','--no-index','-q',str(target)]).returncode or subprocess.check_output(['git','ls-files','--',str(target)]).strip():
        raise SystemExit('Storage credentials must be ignored and untracked')
    broker = parse_env(Path('.env').read_text())
    values = {k: secrets.token_hex(24) for k in ('MONGO_ROOT_PASSWORD','MONGO_API_PASSWORD','MONGO_WORKER_PASSWORD','MONGO_MONITOR_PASSWORD','MINIO_ROOT_PASSWORD','S3_SECRET_ACCESS_KEY','S3_WRITER_SECRET_KEY')}
    values.update(MONGO_ROOT_USER='linqo_admin', MONGO_REPLICA_KEY=secrets.token_hex(48), MINIO_ROOT_USER='linqo_admin', S3_ACCESS_KEY_ID='linqo_reader', S3_WRITER_ACCESS_KEY='linqo_writer', MONGODB_DATABASE='linqo', REPORT_BUCKET='linqo-reports', S3_ENDPOINT='http://minio:9000', S3_REGION='us-east-1')
    uri = mongo_uri
    values['MONGODB_URI']=uri('linqo_api',values['MONGO_API_PASSWORD'],'linqo')
    values['MONGODB_WORKER_URI']=uri('linqo_worker',values['MONGO_WORKER_PASSWORD'],'linqo')
    values['MONGODB_MONITOR_URI']=uri('linqo_monitor',values['MONGO_MONITOR_PASSWORD'],'linqo')
    values['MONGODB_ADMIN_URI']=uri('linqo_admin',values['MONGO_ROOT_PASSWORD'],'admin')
    values['MONGODB_INDEX_URI']=values['MONGODB_URI']
    values['RABBITMQ_URL']='amqp://{}:{}@rabbitmq:5672/{}'.format(*(quote(broker[k],safe='') for k in ('RABBITMQ_DEFAULT_USER','RABBITMQ_DEFAULT_PASS','RABBITMQ_DEFAULT_VHOST')))
    with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:
        out.write(''.join(f'{k}={v}\n' for k,v in values.items()))
    print('Created ignored .env.storage (0600).')

if __name__=='__main__': main()
