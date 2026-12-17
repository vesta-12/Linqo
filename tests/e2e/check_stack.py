"""Exercise a running full stack: link -> clicks -> analytics -> report -> CSV -> monitoring."""
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.request
from uuid import uuid4

CLICKS = 5


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


def call(url, body=None, **headers):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', **headers})
    try:
        with OPENER.open(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def expect(actual, wanted, step):
    if actual != wanted:
        raise SystemExit(f'FAIL {step}: expected {wanted!r}, got {actual!r}')
    print(f'PASS {step}', flush=True)


def wait_for(probe, step, seconds=60):
    """Poll until probe returns a value; connection errors count as not ready yet."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            value = probe()
        except OSError:
            value = None
        if value is not None:
            return value
        time.sleep(1)
    raise SystemExit(f'FAIL {step}: timed out after {seconds}s')


def serving_instance(result, code):
    """Name the instance behind a response, but only for HTTP 200 with the expected link.
    Error responses carry served_by too, so an instance that only fails must not count."""
    status, body = result
    data = json.loads(body) if status == 200 else {}
    if data.get('code') != code:
        raise SystemExit(f'FAIL read link: expected 200 with code {code!r}, got {status} with {data.get("code")!r}')
    return data['served_by']


def main():
    base = sys.argv[1].rstrip('/') if len(sys.argv) > 1 else 'http://localhost:8080'

    wait_for(lambda: True if call(base + '/readyz')[0] == 200 else None, 'readiness')
    print('PASS readiness', flush=True)

    status, body = call(base + '/api/v1/links', {'original_url': 'https://example.com/e2e'})
    expect(status, 201, 'create link')
    code = json.loads(body)['code']

    served = {serving_instance(call(f'{base}/api/v1/links/{code}'), code) for _ in range(10)}
    expect(served, {'api-1', 'api-2'}, 'both API instances serve requests')

    expect([call(f'{base}/r/{code}')[0] for _ in range(CLICKS)], [302] * CLICKS, 'redirects')

    def counted():
        status, body = call(f'{base}/api/v1/links/{code}/analytics')
        total = json.loads(body)['total_clicks'] if status == 200 else 0
        return total if total >= CLICKS else None
    expect(wait_for(counted, 'analytics'), CLICKS, 'worker counted every click once')

    job = str(uuid4())
    status, _ = call(f'{base}/api/v1/links/{code}/reports', {'format': 'csv'}, **{'Idempotency-Key': job})
    expect(status, 202, 'report accepted')

    def finished():
        status, body = call(f'{base}/api/v1/reports/{job}')
        state = json.loads(body)['status'] if status == 200 else None
        return state if state in ('completed', 'failed') else None
    expect(wait_for(finished, 'report'), 'completed', 'report generated')

    status, body = call(f'{base}/api/v1/reports/{job}/download')
    expect(status, 200, 'CSV download')
    rows = list(csv.DictReader(io.StringIO(body.decode())))
    expect(sum(int(row['clicks']) for row in rows), CLICKS, 'CSV contains every click')

    def all_up():
        status, body = call(f'{base}/api/v1/status')
        return True if status == 200 and json.loads(body)['status'] == 'up' else None
    expect(wait_for(all_up, 'monitoring'), True, 'monitoring sees every component up')


if __name__ == '__main__':
    main()
