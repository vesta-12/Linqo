"""Tiny asyncio HTTP health server that shares the consumers' event loop.

It runs in the same loop on purpose: a blocked loop stops answering probes.
"""
import asyncio
import json

import pymongo

HOST = '0.0.0.0'
PORT = 8001
MAX_HEADER_BYTES = 8192
READ_TIMEOUT = 3.0
CLIENT_DEADLINE = 6.0
MAX_CLIENTS = 64
MONGO_BUDGET = 0.7
MONGO_WAIT = 0.9
CLOSE_WAIT = 2.0

REASONS = {
    200: 'OK',
    400: 'Bad Request',
    404: 'Not Found',
    405: 'Method Not Allowed',
    431: 'Request Header Fields Too Large',
    503: 'Service Unavailable',
}


class ConsumerFlag:
    """True only while one consume() loop is connected with its iterator open."""

    def __init__(self):
        self._up = False
        self._connection = None

    def set_up(self, connection):
        self._connection = connection
        self._up = True

    def set_down(self):
        self._up = False
        self._connection = None

    @property
    def connected(self):
        if not self._up:
            return False
        return not getattr(self._connection, 'is_closed', False)


class HealthState:
    def __init__(self):
        self.clicks = ConsumerFlag()
        self.reports = ConsumerFlag()


class MongoProbe:
    """Confirms a writable primary; a hung check is reused, never stacked."""

    def __init__(self, client, budget=MONGO_BUDGET, wait=MONGO_WAIT):
        self.client = client
        self.budget = budget
        self.wait = wait
        self._inflight = None

    def _hello(self):
        with pymongo.timeout(self.budget):
            reply = self.client.admin.command('hello')
        return reply.get('isWritablePrimary') is True

    async def _run(self):
        try:
            return await asyncio.to_thread(self._hello)
        except Exception:
            return False

    async def __call__(self):
        task = self._inflight
        if task is None or task.done():
            task = asyncio.ensure_future(self._run())
            self._inflight = task
        try:
            return bool(await asyncio.wait_for(asyncio.shield(task), self.wait))
        except Exception:
            return False


def encode(status, payload, extra_headers=()):
    body = json.dumps(payload, separators=(',', ':')).encode()
    head = [
        f'HTTP/1.1 {status} {REASONS[status]}',
        'Content-Type: application/json',
        f'Content-Length: {len(body)}',
        'Cache-Control: no-store',
        'Connection: close',
        *extra_headers,
    ]
    return '\r\n'.join(head).encode() + b'\r\n\r\n' + body


class HealthServer:
    def __init__(self, state, mongo_check, host=HOST, port=PORT):
        self.state = state
        self.mongo_check = mongo_check
        self.host = host
        self.port = port
        self.server = None
        self._tasks = set()

    async def start(self):
        # A bind failure raises here so worker startup fails visibly.
        self.server = await asyncio.start_server(
            self._client,
            self.host,
            self.port,
            limit=MAX_HEADER_BYTES,
        )
        return self

    @property
    def bound_port(self):
        return self.server.sockets[0].getsockname()[1]

    async def aclose(self):
        if self.server is None:
            return
        self.server.close()
        for task in list(self._tasks):
            task.cancel()
        try:
            await asyncio.wait_for(self.server.wait_closed(), CLOSE_WAIT)
        except Exception:
            pass

    async def _client(self, reader, writer):
        if len(self._tasks) >= MAX_CLIENTS:
            writer.close()
            return
        task = asyncio.current_task()
        self._tasks.add(task)
        try:
            await asyncio.wait_for(self._serve(reader, writer), CLIENT_DEADLINE)
        except Exception:
            # A client problem must never reach the consumers.
            pass
        finally:
            self._tasks.discard(task)
            try:
                writer.close()
            except Exception:
                pass

    async def _serve(self, reader, writer):
        try:
            raw = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), READ_TIMEOUT)
        except asyncio.LimitOverrunError:
            return await self._send(writer, 431, {'status': 'header_too_large'})
        except asyncio.TimeoutError:
            return
        except asyncio.IncompleteReadError:
            return
        parts = raw.split(b'\r\n', 1)[0].split(b' ')
        if len(parts) != 3 or not parts[2].startswith(b'HTTP/1.'):
            return await self._send(writer, 400, {'status': 'bad_request'})
        method = parts[0].decode('latin-1')
        path = parts[1].decode('latin-1').split('?', 1)[0]
        if path not in ('/healthz', '/readyz'):
            return await self._send(writer, 404, {'status': 'not_found'})
        if method != 'GET':
            return await self._send(
                writer, 405, {'status': 'method_not_allowed'}, ('Allow: GET',)
            )
        if path == '/healthz':
            return await self._send(writer, 200, {'status': 'alive'})
        try:
            mongodb = bool(await self.mongo_check())
        except Exception:
            mongodb = False
        checks = {
            'clicks_consumer': self.state.clicks.connected,
            'reports_consumer': self.state.reports.connected,
            'mongodb': mongodb,
        }
        ready = all(checks.values())
        payload = {'status': 'ready' if ready else 'not_ready', 'checks': checks}
        await self._send(writer, 200 if ready else 503, payload)

    async def _send(self, writer, status, payload, extra_headers=()):
        writer.write(encode(status, payload, extra_headers))
        await writer.drain()

