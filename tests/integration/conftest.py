"""Isolated real dependencies; generated credentials never enter saved evidence."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import secrets
import socket
import subprocess
import tempfile
import time

import httpx2 as httpx
import pika
import pytest

ROOT = Path(__file__).resolve().parents[2]


class Stack:
    def __init__(self, frontend=False, port=None):
        self.project = ('linqo-b5-' if frontend else 'linqo-b4-') + secrets.token_hex(5)
        self.directory = tempfile.TemporaryDirectory(prefix=self.project)
        self.env_file = Path(self.directory.name) / '.env'
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = port or listener.getsockname()[1]
        self.base_url = f'http://127.0.0.1:{port}'
        self.user = 'test_' + secrets.token_hex(4)
        self.password = secrets.token_urlsafe(24)
        self.mongo_user = 'mongo_' + secrets.token_hex(4)
        self.mongo_password = secrets.token_urlsafe(24)
        self.s3_user = 's3_' + secrets.token_hex(6)
        self.s3_password = secrets.token_urlsafe(24)
        self.replica_key = secrets.token_hex(48)
        self.frontend = frontend
        self.image = self.project + ':test'
        values = {
            'COMPOSE_PROJECT_NAME': self.project,
            'LINQO_API_IMAGE': self.image,
            'LINQO_FRONTEND_IMAGE': self.project + '-frontend:test',
            'LINQO_HTTP_PORT': str(port),
            'PUBLIC_BASE_URL': self.base_url,
            'RABBITMQ_DEFAULT_USER': self.user,
            'RABBITMQ_DEFAULT_PASS': self.password,
            'RABBITMQ_DEFAULT_VHOST': 'linqo',
            'TEST_MONGO_REPLICA_KEY': self.replica_key,
            'TEST_S3_ACCESS_KEY': self.s3_user,
            'TEST_S3_SECRET_KEY': self.s3_password,
            'S3_ENDPOINT': 'http://minio-test:9000',
            'S3_ACCESS_KEY_ID': self.s3_user,
            'S3_SECRET_ACCESS_KEY': self.s3_password,
            'REPORT_BUCKET': 'linqo-reports',
            'S3_REGION': 'us-east-1',
            'TEST_MONGO_USER': self.mongo_user,
            'TEST_MONGO_PASS': self.mongo_password,
            'RABBITMQ_URL': f'amqp://{self.user}:{self.password}@rabbitmq:5672/linqo',
            'MONGODB_DATABASE': 'linqo',
            'MONGODB_LINKS_COLLECTION': 'links',
            'MONGODB_URI': f'mongodb://{self.mongo_user}:{self.mongo_password}@mongodb-test:27017/linqo?authSource=admin&directConnection=true',
        }
        values['MONGODB_INDEX_URI'] = values['MONGODB_URI']
        # O_EXCL and mode 0600 apply before credentials are written.
        descriptor = os.open(self.env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w') as output:
            output.write(''.join(f'{key}={value}\n' for key, value in values.items()))
        self.environment = dict(os.environ)
        for key in values:
            self.environment.pop(key, None)
        self.compose = ['docker', 'compose', '--env-file', str(self.env_file), '-p', self.project,
                        '-f', 'docker-compose.broker.yml', '-f', 'docker-compose.api.yml',
                        '-f', 'docker-compose.integration.yml', '-f', 'docker-compose.reports-test.yml']
        if frontend:
            self.compose += ['-f', 'docker-compose.frontend.yml']
        self.client = httpx.Client(base_url=self.base_url, follow_redirects=False, timeout=8, trust_env=False)
        self.evidence = {'phase': 'B.5 product frontend' if frontend else 'B.4 backend quality audit', 'project': self.project,
                         'started_at': datetime.now(timezone.utc).isoformat(),
                         'scope': 'Two real API instances, isolated one-member test replica set and seeded MinIO, real RabbitMQ and nginx; not F6 or the final replica set',
                         'commands': [], 'requests': [], 'observations': {}, 'tests': []}

    def sanitize(self, value):
        for private in [self.password, self.mongo_password, self.user, self.mongo_user, self.s3_user, self.s3_password, self.replica_key, str(self.env_file)]:
            value = value.replace(private, '[REDACTED]')
        return value

    def run(self, arguments, timeout=60):
        command = list(arguments)
        self.evidence['commands'].append(self.sanitize(' '.join(command)))
        process = subprocess.run(command, cwd=ROOT, env=self.environment, text=True,
                                 capture_output=True, timeout=timeout)
        if process.returncode:
            raise RuntimeError(self.sanitize((process.stdout + process.stderr)[-6000:]))
        return process.stdout.strip()

    def dc(self, *arguments, timeout=60):
        return self.run(self.compose + list(arguments), timeout=timeout)

    def start(self):
        self.run(['docker', 'build', '-t', self.image, 'services/api'], timeout=240)
        if self.frontend:
            self.run(['docker', 'build', '-t', self.project+'-frontend:test', 'frontend'],timeout=300)
        self.dc('config', '--quiet')
        self.dc('up', '-d', '--no-build', 'mongodb-test', 'minio-test', 'rabbitmq')
        self.init_replica()
        self.dc('up', '-d', '--no-build', '--wait', '--wait-timeout', '150', timeout=180)
        self.evidence['observations']['minio_version'] = self.dc('exec', '-T', 'minio-test', 'minio', '--version')
        self.evidence['observations']['initial_ps'] = [json.loads(line) for line in self.dc('ps', '--all', '--format', 'json').splitlines() if line.strip()]
        self.evidence['observations']['nginx_validation'] = self.dc('exec', '-T', 'nginx', 'nginx', '-t') or 'nginx -t exited 0'
        if self.frontend:
            self.evidence['observations']['frontend_uid'] = self.dc('exec','-T','frontend','id','-u')
            self.evidence['observations']['frontend_nginx_validation'] = self.dc('exec','-T','frontend','nginx','-t') or 'nginx -t exited 0'
        self.wait_api()

    def init_replica(self):
        script = """const a=db.getSiblingDB('admin');
        a.auth(process.env.MONGO_INITDB_ROOT_USERNAME,process.env.MONGO_INITDB_ROOT_PASSWORD);
        if(a.runCommand({getCmdLineOpts:1}).parsed.replication?.replSet !== 'linqo-test') quit(2);
        try { rs.status(); } catch(e) { if(e.code===94) rs.initiate({_id:'linqo-test',members:[{_id:0,host:'mongodb-test:27017'}]}); else throw e; }
        if(!db.hello().isWritablePrimary) quit(3); print('PASS test-only replica primary');"""
        deadline = time.monotonic() + 60
        while True:
            try:
                self.dc('exec', '-T', 'mongodb-test', 'mongosh', '--quiet', '--eval', script, timeout=10)
                return
            except RuntimeError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(.5)

    def host_port(self, service, port):
        return int(self.dc('port', service, str(port)).rsplit(':', 1)[1])

    def rabbit(self):
        return pika.BlockingConnection(pika.ConnectionParameters('127.0.0.1', self.host_port('rabbitmq', 5672),
            virtual_host='linqo', credentials=pika.PlainCredentials(self.user, self.password),
            socket_timeout=3, blocked_connection_timeout=3, connection_attempts=1))

    def mongo_uri(self):
        return f'mongodb://{self.mongo_user}:{self.mongo_password}@127.0.0.1:{self.host_port("mongodb-test",27017)}/linqo?authSource=admin&directConnection=true'

    def request(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        try:
            body = response.json()
        except ValueError:
            body = response.text
        self.evidence['requests'].append({'method': method, 'path': path,
            'request_json': kwargs.get('json'), 'status': response.status_code,
            'headers': {key: response.headers[key] for key in ['location','x-served-by','cache-control','retry-after'] if key in response.headers},
            'body': body})
        return response

    def wait_api(self):
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            try:
                # A storage-backed 404 demonstrates database recovery, rather than TCP alone.
                if self.client.get('/api/v1/links/ZZZZZZZZ').status_code == 404:
                    return
            except (httpx.HTTPError, OSError):
                pass
            time.sleep(.3)
        raise RuntimeError('API and MongoDB did not become available within 25 seconds')

    def wait_distribution(self, path, timeout=10):
        """Wait for both identities after the documented passive upstream exclusion window."""
        observed = set()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            try:
                response = self.request('GET', path, timeout=min(2, max(.1, remaining)))
                if response.status_code == 200:
                    observed.add(response.json()['served_by'])
                elif response.status_code not in {502, 504}:
                    raise AssertionError('Unexpected response during nginx recovery: ' + str(response.status_code))
            except (httpx.HTTPError, OSError):
                pass
            if observed == {'api-1','api-2'}:
                return observed
            time.sleep(min(.2, max(0, deadline-time.monotonic())))
        raise AssertionError('Both real API identities were not observed within recovery budget: ' + str(sorted(observed)))

    def recover(self, service):
        self.dc('start', service)
        self.dc('up', '-d', '--no-build', '--wait', '--wait-timeout', '90', service, timeout=120)
        self.wait_api()

    async def with_database(self, action):
        from pymongo import AsyncMongoClient
        client = AsyncMongoClient(self.mongo_uri(), tz_aware=True, serverSelectionTimeoutMS=2000)
        try:
            return await action(client.linqo)
        finally:
            await client.close()

    def database(self, action):
        import asyncio
        return asyncio.run(self.with_database(action))

    async def with_s3(self, action):
        from aiobotocore.session import get_session
        from botocore.config import Config
        endpoint = 'http://127.0.0.1:' + str(self.host_port('minio-test',9000))
        async with get_session().create_client('s3',endpoint_url=endpoint,region_name='us-east-1',
                aws_access_key_id=self.s3_user,aws_secret_access_key=self.s3_password,
                config=Config(connect_timeout=2,read_timeout=2,retries={'total_max_attempts':1},
                              s3={'addressing_style':'path'},proxies={})) as client:
            return await action(client)

    def s3(self, action):
        import asyncio
        return asyncio.run(self.with_s3(action))

    def finish(self):
        try:
            for service in (['api-1','api-2','nginx','frontend'] if self.frontend else ['api-1','api-2','nginx']):
                try:
                    self.evidence['observations'][service + '_logs'] = self.dc('logs','--no-color','--no-log-prefix',service)
                except Exception as error:
                    # Evidence capture must never prevent disposal of this isolated test project.
                    self.evidence.setdefault('log_capture_errors', {})[service] = self.sanitize(str(error))
            self.dc('down','--volumes','--remove-orphans', timeout=90)
            assert not self.dc('ps','--all','--quiet'), 'Test containers remain'
            self.evidence['cleanup'] = 'PASS: isolated containers, networks and volumes removed'
        except Exception as error:
            self.evidence['cleanup'] = 'FAIL: ' + str(error)
            raise
        finally:
            self.client.close()
            self.directory.cleanup()
            self.evidence['finished_at'] = datetime.now(timezone.utc).isoformat()
            folder = ROOT / 'logs' / 'api'
            folder.mkdir(parents=True, exist_ok=True)
            output = folder / (self.project + '-integration.json')
            output.write_text(self.sanitize(json.dumps(self.evidence, indent=2)) + '\n')
            print('Integration evidence: ' + str(output))


@pytest.fixture(scope='session')
def stack():
    value = Stack()
    try:
        value.start()
        yield value
    finally:
        value.finish()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if 'stack' in item.funcargs and report.when == 'call':
        item.funcargs['stack'].evidence['tests'].append({'test': item.name, 'outcome': report.outcome, 'seconds': round(report.duration, 3)})


@pytest.fixture
def stack_factory():
    """Construct runner state without starting Docker for isolation/cleanup regressions."""
    return Stack
