"""Failure experiments against a running Linqo stack: stop an API, or kill the MongoDB primary.

Usage: python tests/experiments/failure_experiments.py {api,mongodb} [--base-url URL] [--project NAME]
Writes logs/experiments/<UTC time>_<experiment>/ with timeline.jsonl, summary.json and timeline.md.
The file holds observations only; the expected reasoning lives in docs/architecture.md.
"""
import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUEST_TIMEOUT = 8          # seconds per HTTP request
BASELINE_SECONDS = 10
API_OBSERVE_SECONDS = 30
MONGO_MIN_OBSERVE_SECONDS = 40
RECOVERY_LIMIT = 120         # every wait for recovery is bounded by this
ANALYTICS_LIMIT = 60
MAX_GAP_MS = 2000            # "no sustained outage" means no gap this long
MONITORING_NOTICE_MS = 15000 # monitoring must report "not up" within this time of the first event
MAX_WRITE_OUTAGE_MS = 30000  # a MongoDB election must not stop writes longer than this
SERVICES = ['api-1', 'api-2', 'mongo1', 'mongo2', 'mongo3', 'worker', 'rabbitmq', 'nginx', 'monitoring']
MONGO_MEMBERS = ['mongo1', 'mongo2', 'mongo3']
# No quotes inside, so the argument survives Windows and Linux command lines unchanged.
HELLO_EVAL = ('const h = db.hello(); JSON.stringify({writable: h.isWritablePrimary, secondary: h.secondary, '
              'primary: h.primary || null, setVersion: h.setVersion, '
              'electionId: h.electionId ? h.electionId.toString() : null})')


# ---------- pure functions: they only read the timeline, so they are unit tested ----------

def end_ms(event):
    return event['elapsed_ms'] + event.get('duration_ms', 0)


def of_kind(events, kind):
    return [event for event in events if event['kind'] == kind]


def successes(events):
    return [event for event in events if event.get('ok')]


def phase_of(elapsed_ms, restart_ms):
    """A request belongs to the phase in which it STARTED."""
    if elapsed_ms < 0:
        return 'baseline'
    if restart_ms is None or elapsed_ms < restart_ms:
        return 'failure'
    return 'after_restart'


def outcome_label(event):
    return str(event['status']) if event.get('status') is not None else str(event.get('error'))


def failures_by_phase(events, restart_ms):
    """Count failed requests per phase and per HTTP status or exception class."""
    grouped = {'baseline': {}, 'failure': {}, 'after_restart': {}}
    for event in events:
        if not event.get('ok'):
            counts = grouped[phase_of(event['elapsed_ms'], restart_ms)]
            counts[outcome_label(event)] = counts.get(outcome_label(event), 0) + 1
    return grouped


def failure_edges(events):
    """First and last failed request that started at or after the failure command."""
    failed = [e for e in events if not e.get('ok') and e['elapsed_ms'] >= 0]
    return (failed[0], failed[-1]) if failed else (None, None)


def longest_gap(ok_events, window_start, window_end):
    """Longest stretch inside the window with no successful response finishing.
    With no success at all, the gap is the whole window."""
    best = {'gap_ms': 0, 'from_ms': window_start, 'to_ms': window_start}
    previous = window_start
    finishes = sorted(end_ms(e) for e in ok_events if window_start <= end_ms(e) <= window_end)
    for finish in finishes + [window_end]:
        if finish - previous > best['gap_ms']:
            best = {'gap_ms': finish - previous, 'from_ms': previous, 'to_ms': finish}
        previous = finish
    return best


def time_window(events):
    if not events:
        return 0, 0
    return min(e['elapsed_ms'] for e in events), max(end_ms(e) for e in events)


def outage(events):
    """From the last success before the first failure to the first success after it."""
    first, _ = failure_edges(events)
    if first is None:
        return {'failures': 0, 'recovered': True, 'duration_ms': 0, 'last_success_before_ms': None,
                'first_failure_ms': None, 'first_success_after_ms': None}
    before = [end_ms(e) for e in successes(events) if end_ms(e) <= first['elapsed_ms']]
    after = [end_ms(e) for e in successes(events) if e['elapsed_ms'] > first['elapsed_ms']]
    start = max(before) if before else None
    finish = min(after) if after else None
    duration = finish - start if start is not None and finish is not None else None
    failures = len([e for e in events if not e.get('ok') and e['elapsed_ms'] >= 0])
    return {'failures': failures, 'recovered': finish is not None, 'duration_ms': duration,
            'last_success_before_ms': start, 'first_failure_ms': first['elapsed_ms'],
            'first_success_after_ms': finish}


def outcome_counts(events, start_ms, finish_ms):
    """Every status or exception seen by requests that started inside [start_ms, finish_ms]."""
    counts = {}
    for event in events:
        if start_ms <= event['elapsed_ms'] <= finish_ms:
            counts[outcome_label(event)] = counts.get(outcome_label(event), 0) + 1
    return counts


def spanning(events):
    """Requests that started before the failure command and ended after it."""
    return [{'kind': e['kind'], 'started_ms': e['elapsed_ms'], 'ended_ms': end_ms(e), 'ok': e.get('ok'),
             'outcome': outcome_label(e), 'counted_in_phase': 'baseline'}
            for e in events if e['elapsed_ms'] < 0 <= end_ms(e)]


def first_event(events, test, after_ms):
    for event in sorted(events, key=lambda e: e['elapsed_ms']):
        if event['elapsed_ms'] >= after_ms and test(event):
            return event
    return None


def last_event(events, test, before_ms):
    found = [e for e in events if end_ms(e) <= before_ms and test(e)]
    return max(found, key=end_ms) if found else None


def state_changes(events, field):
    """Every moment an event's field differs from the previous event's value."""
    changes, previous = [], None
    for event in sorted(events, key=lambda e: e['elapsed_ms']):
        if event.get(field) != previous:
            changes.append({'elapsed_ms': event['elapsed_ms'], 'at': event['at'], 'from': previous,
                            'to': event.get(field)})
            previous = event.get(field)
    return changes[1:]    # the first value is not a change


def max_value(events, field, after_ms=0):
    values = [e[field] for e in events if e['elapsed_ms'] >= after_ms and e.get(field) is not None]
    return max(values) if values else None


def value_at_edge(events, field, before_ms=None):
    """Last non-null value of a field; with before_ms, the last one taken before that moment."""
    found = [e for e in events if e.get(field) is not None and (before_ms is None or e['elapsed_ms'] < before_ms)]
    return found[-1][field] if found else None


def click_bounds(acknowledged, uncertain, total):
    """Proves: every confirmed click is counted, and the surplus is at most the number of uncertain
    clicks. A click whose response was lost (timeout, 502) may still have been accepted and counted;
    this is not an exactly-once claim."""
    return {'acknowledged': acknowledged, 'uncertain': uncertain, 'total': total,
            'lower': acknowledged, 'upper': acknowledged + uncertain,
            'within_bounds': total is not None and acknowledged <= total <= acknowledged + uncertain}


def build_timeline(raw_events, zero):
    """Turn raw events (monotonic seconds) into timeline rows, 0 ms = the failure command."""
    rows = []
    for raw in sorted(raw_events, key=lambda e: e['t']):
        row = {'at': raw['at'], 'elapsed_ms': round((raw['t'] - zero) * 1000), 'kind': raw['kind']}
        if raw.get('dur') is not None:
            row['duration_ms'] = round(raw['dur'] * 1000)
        row.update({k: v for k, v in raw.items() if k not in ('t', 'at', 'dur', 'kind')})
        rows.append(row)
    return rows


def status_fields(data):
    """The few monitoring facts we keep from /api/v1/status. No headers, no raw error text."""
    parts = {c.get('name'): c for c in data.get('components', []) if isinstance(c, dict)}
    mongo = parts.get('mongodb', {}).get('details', {})
    rabbit = parts.get('rabbitmq', {}).get('details', {})
    return {'system': data.get('status'), 'components': {n: c.get('status') for n, c in parts.items()},
            'mongodb_primary': mongo.get('primary'), 'majority_write': mongo.get('majority_write'),
            'clicks_queued': rabbit.get('clicks_queued'), 'reports_queued': rabbit.get('reports_queued'),
            'dead_letters': rabbit.get('dead_letters')}


def parse_hello(text):
    """Read the JSON line printed by HELLO_EVAL; None when mongosh printed something else."""
    for line in reversed(text.splitlines()):
        if line.startswith('{'):
            try:
                raw = json.loads(line)
            except ValueError:
                return None
            role = 'primary' if raw.get('writable') else 'secondary' if raw.get('secondary') else 'other'
            primary = raw.get('primary')
            return {'role': role, 'primary': primary.split(':')[0] if primary else None,
                    'election_id': raw.get('electionId'), 'set_version': raw.get('setVersion')}
    return None


def reports_failure(event):
    """True only for an answer from monitoring that says degraded or down. A failed status request
    (502, timeout) carries no status: it is not proof that monitoring saw anything."""
    return event['ok'] and event.get('system') in ('degraded', 'down')


def final_system_status(statuses):
    """What the very last status request said; None when that request failed."""
    last = max(statuses, key=lambda e: e['elapsed_ms'], default=None)
    return last.get('system') if last and last['ok'] else None


def monitoring_noticed(results):
    """Monitoring has to see the failure, not stay on "up" while it happens."""
    ms = results['monitoring_not_up_ms']
    return make_check(f'monitoring reported not up within {MONITORING_NOTICE_MS // 1000} s',
                      ms is not None and ms <= MONITORING_NOTICE_MS, ms)


def make_check(name, passed, detail):
    return {'name': name, 'passed': bool(passed), 'detail': detail}


def key_events(events):
    """Short list of the moments worth reading: marks, state changes and first/last failures."""
    rows = [{'elapsed_ms': e['elapsed_ms'], 'at': e['at'], 'text': e['label'].replace('_', ' ')}
            for e in of_kind(events, 'mark')]
    for change in state_changes(of_kind(events, 'status'), 'system'):
        rows.append({**change, 'text': f"monitoring system {change['from']} -> {change['to']}"})
    primaries = [e for e in of_kind(events, 'hello') if e.get('role') == 'primary']
    for change in state_changes(primaries, 'member'):
        rows.append({**change, 'text': f"primary seen: {change['from']} -> {change['to']}"})
    for kind in ('request', 'write', 'read', 'click'):
        first, last = failure_edges(of_kind(events, kind))
        for label, event in (('first', first), ('last', last)):
            if event:
                rows.append({'elapsed_ms': event['elapsed_ms'], 'at': event['at'],
                             'text': f'{label} failed {kind}: {outcome_label(event)}'})
    return sorted(rows, key=lambda r: r['elapsed_ms'])


def render_markdown(summary):
    lines = [f"# {summary['experiment']} experiment: {summary['status']}", '',
             f"commit {summary['commit']} (dirty tree: {summary['dirty']})", '',
             '| elapsed s | UTC time | event |', '|---|---|---|']
    for row in summary['key_events']:
        lines.append(f"| {row['elapsed_ms'] / 1000:.1f} | {row['at']} | {row['text']} |")
    lines += ['', '| check | result | detail |', '|---|---|---|']
    for check in summary['checks']:
        lines.append(f"| {check['name']} | {'pass' if check['passed'] else 'FAIL'} | {check['detail']} |")
    return '\n'.join(lines) + '\n'


# ---------- one experiment run: shared state, HTTP and Docker helpers ----------

def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None    # a 302 must come back as a status, not be followed


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


class Run:
    """Everything one experiment collects. Threads add events; the lock keeps the list safe."""

    def __init__(self, experiment, base, project):
        self.experiment, self.base, self.project = experiment, base, project
        self.run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        self.out_dir = ROOT / 'logs' / 'experiments' / f'{self.run_id}_{experiment}'
        self.lock = threading.Lock()
        self.events, self.commands, self.loads = [], {}, []
        self.start_t = time.monotonic()
        self.zero = self.restart_t = None
        self.stopped = self.restored = self.error = None
        self.facts = {}    # target, survivor, old primary, verification results

    def container(self, service):
        return f'{self.project}-{service}-1'

    def add(self, kind, event):
        event['kind'] = kind
        with self.lock:
            self.events.append(event)

    def find(self):
        with self.lock:
            return list(self.events)

    def mark(self, label, **fields):
        t = time.monotonic()
        self.add('mark', {'t': t, 'at': now_iso(), 'label': label, **fields})
        say(self, label.replace('_', ' '))
        return t

    def elapsed_ms(self, t):
        return None if t is None else round((t - (self.zero or self.start_t)) * 1000)


def say(run, text):
    print(f'[{time.monotonic() - run.start_t:6.1f}s] {text}', flush=True)


def execute(run, command, timeout=120):
    """Run one command without a shell and remember it, so summary.json lists what was done."""
    text = ' '.join(command)
    with run.lock:
        run.commands[text] = run.commands.get(text, 0) + 1
    done = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          timeout=timeout, cwd=str(ROOT))
    return done.returncode, done.stdout.strip()


def docker(run, *args, timeout=120):
    return execute(run, ['docker', *args], timeout)


def error_name(error):
    reason = getattr(error, 'reason', None)    # URLError wraps the real exception
    return type(reason if isinstance(reason, Exception) else error).__name__


def fetch(method, url, body=None):
    """One HTTP request. Never raises: a failure is data. The timeout applies to each socket wait."""
    result = {'t': time.monotonic(), 'at': now_iso(), 'status': None, 'error': None,
              'served_by': None, 'data': None}
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json'})
    try:
        with OPENER.open(request, timeout=REQUEST_TIMEOUT) as response:
            result['status'] = response.status
            read_reply(result, response)
    except urllib.error.HTTPError as error:
        result['status'] = error.code
        try:
            read_reply(result, error)
        except Exception as inner:
            result['error'] = error_name(inner)
    except Exception as error:
        result['error'] = error_name(error)
    result['dur'] = time.monotonic() - result['t']
    return result


def read_reply(result, response):
    try:
        result['data'] = json.loads(response.read())
    except ValueError:
        result['data'] = None
    result['served_by'] = response.headers.get('X-Served-By')
    if result['served_by'] is None and isinstance(result['data'], dict):
        result['served_by'] = result['data'].get('served_by')


def to_event(result, ok, **extra):
    event = {key: result[key] for key in ('t', 'at', 'dur', 'status', 'error', 'served_by')}
    event.update(ok=ok, **extra)
    return event


def json_of(result):
    return result['data'] if isinstance(result['data'], dict) else {}


# ---------- load generators: what each background request does ----------

def status_action(run):
    result = fetch('GET', run.base + '/api/v1/status')
    ok = result['status'] == 200 and result['error'] is None
    event = to_event(result, ok)
    if ok:
        event.update(status_fields(json_of(result)))
    return event


def read_action(run, code, url):
    result = fetch('GET', f'{run.base}/api/v1/links/{code}')
    ok = result['status'] == 200 and result['error'] is None and json_of(result).get('original_url') == url
    return to_event(result, ok)


def write_action(run, number):
    url = f'https://example.com/experiment/{run.run_id}/{number}'
    result = fetch('POST', run.base + '/api/v1/links', {'original_url': url})
    code = json_of(result).get('code')
    ok = result['status'] == 201 and result['error'] is None and bool(code)
    return to_event(result, ok, outcome='acknowledged' if ok else 'uncertain', original_url=url,
                    code=code if ok else None)


def click_action(run, code):
    result = fetch('GET', f'{run.base}/r/{code}')
    ok = result['status'] == 302 and result['error'] is None
    return to_event(result, ok, outcome='acknowledged' if ok else 'uncertain')


class Load:
    """Starts one request every 1/per_second seconds on a fixed schedule, each in its own thread,
    so a request stuck for 8 s never delays the next one (no blind spot)."""

    def __init__(self, run, kind, per_second, action):
        self.run, self.kind, self.period, self.action = run, kind, 1.0 / per_second, action
        self.stopping, self.workers, self.scheduler = threading.Event(), [], None
        run.loads.append(self)

    def start(self):
        self.scheduler = threading.Thread(target=self._schedule, daemon=True)
        self.scheduler.start()

    def _schedule(self):
        due, number = time.monotonic(), 0
        while not self.stopping.is_set():
            worker = threading.Thread(target=self._one, args=(number,), daemon=True)
            worker.start()
            self.workers.append(worker)
            number += 1
            due += self.period
            self.stopping.wait(max(0, due - time.monotonic()))

    def _one(self, number):
        try:
            event = self.action(number)
        except Exception as error:
            event = {'t': time.monotonic(), 'at': now_iso(), 'ok': False, 'error': type(error).__name__}
        self.run.add(self.kind, event)

    def stop(self):
        self.stopping.set()
        if self.scheduler is not None:
            self.scheduler.join()
            for worker in self.workers:
                worker.join(REQUEST_TIMEOUT + 5)


def ask_hello(run, member):
    """Ask one MongoDB member who it thinks the primary is (db.hello needs no credentials)."""
    start, at = time.monotonic(), now_iso()
    event = {'t': start, 'at': at, 'member': member, 'ok': False}
    try:
        code, text = docker(run, 'exec', run.container(member), 'mongosh', '--quiet', '--eval', HELLO_EVAL,
                            timeout=30)
        hello = parse_hello(text) if code == 0 else None
        if hello:
            event.update(hello, ok=True)
    except Exception as error:
        event['error'] = type(error).__name__
    event['dur'] = time.monotonic() - start
    return event


class HelloPoller:
    """Asks the members in turn, continuously. Members in `skip` (the killed one) are not asked."""

    def __init__(self, run):
        self.run, self.skip, self.stopping = run, set(), threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()

    def _loop(self):
        while not self.stopping.is_set():
            for member in MONGO_MEMBERS:
                if member not in self.skip and not self.stopping.is_set():
                    self.run.add('hello', ask_hello(self.run, member))
            self.stopping.wait(0.1)

    def stop(self):
        self.stopping.set()
        if self.thread.is_alive():
            self.thread.join(40)


def wait_until(test, limit_seconds, minimum_seconds=0):
    """Poll test() every half second; True once it holds and minimum_seconds have passed."""
    begin = time.monotonic()
    while time.monotonic() - begin < limit_seconds:
        if time.monotonic() - begin >= minimum_seconds and test():
            return True
        time.sleep(0.5)
    return False


# ---------- shared steps ----------

def preflight(run):
    """Refuse to start unless every container runs and monitoring says up."""
    code, text = docker(run, 'ps', '--format', '{{.Names}}')
    running = set(text.split())
    missing = [run.container(s) for s in SERVICES if run.container(s) not in running]
    if code != 0 or missing:
        raise RuntimeError(f'preflight: containers not running: {missing or "docker ps failed"}')
    status = status_action(run)
    if status.get('system') != 'up':
        raise RuntimeError(f"preflight: monitoring status is {status.get('system')!r}, not up")
    run.mark('preflight_ok')


def create_link(run, label):
    url = f'https://example.com/experiment/{run.run_id}/{label}'
    result = fetch('POST', run.base + '/api/v1/links', {'original_url': url})
    if result['status'] != 201:
        raise RuntimeError(f"setup: creating the {label} link returned {result['status'] or result['error']}")
    return json_of(result)['code'], url


def monitoring_up_since(run, after_t):
    statuses = [e for e in run.find() if e['kind'] == 'status' and e['t'] > after_t]
    return bool(statuses) and statuses[-1].get('system') == 'up'


def inject_failure(run, container, *docker_args):
    """0 ms on the timeline is the instant just before this command starts."""
    run.stopped = container
    run.zero = run.mark('failure_command')
    code, _ = docker(run, *docker_args, container)
    run.mark('failure_returned', exit_code=code)
    if code != 0:
        raise RuntimeError(f'docker {docker_args[0]} {container} failed with exit code {code}')


def restart_container(run, container):
    run.restart_t = run.mark('restart_command')
    code, _ = docker(run, 'start', container)
    run.restored = code == 0
    run.mark('restart_returned', exit_code=code)


def stop_loads(run):
    for load in run.loads:
        load.stop()


def restore(run):
    """Called from finally: whatever happened, try to bring the stopped container back."""
    if run.stopped is None or run.restored:
        return
    try:
        code, _ = docker(run, 'start', run.stopped)
        run.restored = code == 0
    except Exception:
        run.restored = False
    if run.restored:
        say(run, f'restored {run.stopped}')
    else:
        print(f'RESTORE FAILED: run "docker start {run.stopped}" yourself before doing anything else.', flush=True)


# ---------- experiment: stop one API ----------

def api_experiment(run):
    preflight(run)
    code, url = create_link(run, 'read')
    for load in (Load(run, 'request', 10, lambda n: read_action(run, code, url)),
                 Load(run, 'status', 1, lambda n: status_action(run))):
        load.start()
    run.mark('baseline_start')
    time.sleep(BASELINE_SECONDS)
    served = [e['served_by'] for e in run.find() if e['kind'] == 'request' and e['ok']]
    if set(served) != {'api-1', 'api-2'}:
        raise RuntimeError(f'baseline saw {sorted(set(served))}, need both api-1 and api-2')
    target = served[-1]    # whoever answered the last baseline request
    run.facts.update(target=target, survivor='api-2' if target == 'api-1' else 'api-1')
    container = run.container(target)
    inject_failure(run, container, 'stop')
    time.sleep(API_OBSERVE_SECONDS)
    restart_container(run, container)

    def rejoined():
        again = [e for e in run.find() if e['kind'] == 'request' and e['ok'] and e['served_by'] == target
                 and e['t'] > run.restart_t]
        return bool(again) and monitoring_up_since(run, run.restart_t)
    run.mark('recovered' if wait_until(rejoined, RECOVERY_LIMIT) else 'recovery_timeout')
    stop_loads(run)
    run.add('status', status_action(run))    # one last look after the load has stopped


def analyse_api(events, facts, restart_ms):
    requests = of_kind(events, 'request')
    target, survivor = facts['target'], facts['survivor']
    first, last = failure_edges(requests)
    start, finish = time_window(requests)
    by = lambda who: lambda e: e.get('served_by') == who
    stopped_before = last_event(requests, by(target), 0)
    stopped_after = first_event(requests, by(target), restart_ms or 0)
    statuses = of_kind(events, 'status')
    not_up = first_event(statuses, reports_failure, 0)
    up_again = first_event(statuses, lambda e: e.get('system') == 'up', not_up['elapsed_ms']) if not_up else None
    results = {
        'stopped_instance': target, 'surviving_instance': survivor, 'requests': len(requests),
        'baseline_identities': sorted({e['served_by'] for e in requests if e['elapsed_ms'] < 0 and e['ok']}),
        'failures_by_phase': failures_by_phase(requests, restart_ms),
        'first_failure_ms': first['elapsed_ms'] if first else None,
        'last_failure_ms': last['elapsed_ms'] if last else None,
        'longest_gap_without_success': longest_gap(successes(requests), start, finish),
        'survivor_longest_gap_while_down': longest_gap([e for e in successes(requests) if by(survivor)(e)],
                                                       0, restart_ms if restart_ms is not None else finish),
        'last_response_by_stopped_before_stop_ms': end_ms(stopped_before) if stopped_before else None,
        'first_response_by_stopped_after_restart_ms': end_ms(stopped_after) if stopped_after else None,
        'requests_spanning_the_stop': spanning(requests),
        'monitoring_not_up_ms': not_up['elapsed_ms'] if not_up else None,
        'monitoring_up_again_ms': up_again['elapsed_ms'] if up_again else None,
        'final_system_status': final_system_status(statuses)}
    checks = [
        make_check('baseline saw both instances', results['baseline_identities'] == ['api-1', 'api-2'],
                   results['baseline_identities']),
        make_check('survivor served throughout', results['survivor_longest_gap_while_down']['gap_ms'] < MAX_GAP_MS,
                   f"longest gap {results['survivor_longest_gap_while_down']['gap_ms']} ms"),
        make_check(f'longest gap without any success < {MAX_GAP_MS / 1000:g} s', results['longest_gap_without_success']['gap_ms'] < MAX_GAP_MS,
                   f"{results['longest_gap_without_success']['gap_ms']} ms"),
        monitoring_noticed(results),
        make_check('stopped instance rejoined', stopped_after is not None, results['first_response_by_stopped_after_restart_ms']),
        make_check('system up at end', results['final_system_status'] == 'up', results['final_system_status'])]
    return results, checks


# ---------- experiment: kill the MongoDB primary ----------

def find_primary(run):
    """Ask every member in turn; never assume mongo1 is the primary."""
    for member in MONGO_MEMBERS:
        event = ask_hello(run, member)
        run.add('hello', event)
        if event['ok'] and event['role'] == 'primary':
            return member
    raise RuntimeError('no MongoDB member reports itself as primary')


def read_back(run, code, url):
    """True when the link is readable with the right original_url (up to 3 tries)."""
    for _ in range(3):
        result = fetch('GET', f'{run.base}/api/v1/links/{code}')
        if result['status'] == 200 and json_of(result).get('original_url') == url:
            return True
        time.sleep(1)
    return False


def stable_click_total(run, code, minimum):
    """Poll analytics until the total is >= minimum and unchanged between two polls."""
    deadline, previous = time.monotonic() + ANALYTICS_LIMIT, None
    while time.monotonic() < deadline:
        result = fetch('GET', f'{run.base}/api/v1/links/{code}/analytics')
        total = json_of(result).get('total_clicks') if result['status'] == 200 else None
        if total is not None and total >= minimum and total == previous:
            return total, True
        previous = total if total is not None else previous
        time.sleep(2)
    return previous, False


def verify_mongodb(run, click_code):
    events = run.find()
    acknowledged = [e for e in events if e['kind'] == 'write' and e['ok']]
    unreadable = [e['code'] for e in acknowledged if not read_back(run, e['code'], e['original_url'])]
    clicks = [e for e in events if e['kind'] == 'click']
    acked_clicks = len([e for e in clicks if e['ok']])
    total, stable = stable_click_total(run, click_code, acked_clicks)
    run.add('status', status_action(run))
    run.facts['verification'] = {
        'acknowledged_links': len(acknowledged), 'unreadable_codes': unreadable,
        'click_total_stable': stable,
        'clicks': click_bounds(acked_clicks, len(clicks) - acked_clicks, total)}
    say(run, f'verified {len(acknowledged)} acknowledged links, click total {total}')


def mongodb_experiment(run):
    preflight(run)
    read_code, read_url = create_link(run, 'read')
    click_code, _ = create_link(run, 'click')
    poller = HelloPoller(run)
    run.loads.append(poller)    # same stop() as the load generators
    for load in (Load(run, 'write', 2, lambda n: write_action(run, n)),
                 Load(run, 'read', 5, lambda n: read_action(run, read_code, read_url)),
                 Load(run, 'click', 2, lambda n: click_action(run, click_code)),
                 Load(run, 'status', 1, lambda n: status_action(run))):
        load.start()
    poller.start()
    run.mark('baseline_start')
    time.sleep(BASELINE_SECONDS)
    old = find_primary(run)
    run.facts['old_primary'] = old
    say(run, f'current primary is {old}')
    inject_failure(run, run.container(old), 'kill')
    poller.skip.add(old)

    def new_primary_and_writes():
        events = run.find()
        elected = [e for e in events if e['kind'] == 'hello' and e['t'] > run.zero and e.get('role') == 'primary'
                   and e['member'] != old]
        written = [e for e in events if e['kind'] == 'write' and e['ok'] and e['t'] > run.zero]
        return bool(elected) and bool(written)
    found = wait_until(new_primary_and_writes, RECOVERY_LIMIT, MONGO_MIN_OBSERVE_SECONDS)
    run.mark('new_primary_and_writes_seen' if found else 'no_new_primary_in_time')
    restart_container(run, run.container(old))
    poller.skip.discard(old)

    def old_is_secondary():
        back = [e for e in run.find() if e['kind'] == 'hello' and e['member'] == old and e['t'] > run.restart_t
                and e.get('role') == 'secondary']
        return bool(back) and monitoring_up_since(run, run.restart_t)
    run.mark('recovered' if wait_until(old_is_secondary, RECOVERY_LIMIT) else 'recovery_timeout')
    stop_loads(run)
    verify_mongodb(run, click_code)


def kind_results(items, restart_ms):
    """Outage numbers for one load kind (write, read or click)."""
    gap = outage(items)
    window_end = gap['first_success_after_ms'] if gap['first_success_after_ms'] is not None else time_window(items)[1]
    start = gap['first_failure_ms'] if gap['first_failure_ms'] is not None else 0
    return {'requests': len(items), 'failures_by_phase': failures_by_phase(items, restart_ms), 'outage': gap,
            'outcomes_from_first_failure_to_recovery': outcome_counts(items, start, window_end),
            'requests_spanning_the_kill': spanning(items)}


def analyse_mongodb(events, facts, restart_ms):
    old = facts['old_primary']
    hellos, statuses = of_kind(events, 'hello'), of_kind(events, 'status')
    elected = first_event(hellos, lambda e: e.get('role') == 'primary' and e['member'] != old, 0)
    new = elected['member'] if elected else None
    seen_by_monitoring = first_event(statuses, lambda e: new is not None and e.get('mongodb_primary') == new, 0)
    old_primary_hello = last_event(hellos, lambda e: e.get('role') == 'primary' and e['member'] == old, 0)
    rejoined = first_event(hellos, lambda e: e['member'] == old and e.get('role') == 'secondary', restart_ms or 0)
    not_up = first_event(statuses, reports_failure, 0)
    up_again = first_event(statuses, lambda e: e.get('system') == 'up', not_up['elapsed_ms']) if not_up else None
    verification = facts.get('verification', {})
    dead_before, dead_after = value_at_edge(statuses, 'dead_letters', 0), value_at_edge(statuses, 'dead_letters')
    results = {
        'old_primary': old, 'new_primary': new,
        'old_primary_election_id': old_primary_hello.get('election_id') if old_primary_hello else None,
        'new_primary_election_id': elected.get('election_id') if elected else None,
        'new_primary_set_version': elected.get('set_version') if elected else None,
        'new_primary_first_seen_ms': end_ms(elected) if elected else None,
        'monitoring_first_reported_new_primary_ms': seen_by_monitoring['elapsed_ms'] if seen_by_monitoring else None,
        'monitoring_not_up_ms': not_up['elapsed_ms'] if not_up else None,
        'monitoring_up_again_ms': up_again['elapsed_ms'] if up_again else None,
        'max_clicks_queued': max_value(statuses, 'clicks_queued'), 'max_reports_queued': max_value(statuses, 'reports_queued'),
        'dead_letters_baseline': dead_before, 'dead_letters_final': dead_after,
        'old_primary_rejoined_ms': end_ms(rejoined) if rejoined else None,
        'old_primary_role_when_rejoined': rejoined.get('role') if rejoined else None,
        'final_system_status': final_system_status(statuses),
        'write': kind_results(of_kind(events, 'write'), restart_ms),
        'read': kind_results(of_kind(events, 'read'), restart_ms),
        'click': kind_results(of_kind(events, 'click'), restart_ms),
        'verification': verification}
    clicks = verification.get('clicks', {})
    checks = [
        make_check('a new primary was elected', new is not None and new != old, f'{old} -> {new}'),
        make_check('writes succeeded again', results['write']['outage']['recovered'], results['write']['outage']['duration_ms']),
        make_check(f'write outage at most {MAX_WRITE_OUTAGE_MS // 1000} s',
                   results['write']['outage']['duration_ms'] is not None
                   and results['write']['outage']['duration_ms'] <= MAX_WRITE_OUTAGE_MS, results['write']['outage']['duration_ms']),
        monitoring_noticed(results),
        make_check('every acknowledged link readable with the right original_url',
                   bool(verification) and not verification['unreadable_codes'],
                   f"{verification.get('acknowledged_links')} checked, unreadable {verification.get('unreadable_codes')}"),
        make_check('click total stable and acknowledged <= total <= acknowledged + uncertain',
                   verification.get('click_total_stable') and clicks.get('within_bounds'), clicks),
        make_check('dead_letters did not grow', dead_after is not None and dead_before is not None and dead_after <= dead_before,
                   f'{dead_before} -> {dead_after}'),
        make_check('old primary rejoined as secondary', rejoined is not None, results['old_primary_role_when_rejoined']),
        make_check('system up at end', results['final_system_status'] == 'up', results['final_system_status'])]
    return results, checks


# ---------- finishing: summary, files, exit code ----------

def git_state(run):
    try:
        _, commit = execute(run, ['git', 'rev-parse', 'HEAD'])
        _, changes = execute(run, ['git', 'status', '--porcelain'])
        return commit or 'unknown', bool(changes)
    except Exception:
        return 'unknown', None


def finish(run, commit, dirty):
    zero = run.zero if run.zero is not None else run.start_t
    events = build_timeline(run.find(), zero)
    results, checks = {}, []
    if run.zero is not None:    # without a failure command there is nothing to analyse
        try:
            analyse = {'api': analyse_api, 'mongodb': analyse_mongodb}[run.experiment]
            results, checks = analyse(events, run.facts, run.elapsed_ms(run.restart_t))
        except Exception as error:
            run.error = run.error or f'analysis failed: {type(error).__name__}: {error}'
    restore_failed = run.stopped is not None and not run.restored
    failed = bool(run.error) or restore_failed or not all(c['passed'] for c in checks)
    summary = {
        'experiment': run.experiment, 'status': 'failed' if failed else 'passed', 'error': run.error,
        'commit': commit, 'dirty': dirty, 'started_at_utc': run.run_id,
        'base_url': run.base, 'project': run.project,
        'commands': [{'command': c, 'count': n} for c, n in run.commands.items()],
        'restore_failed': restore_failed, 'results': results, 'checks': checks, 'key_events': key_events(events)}
    run.out_dir.mkdir(parents=True, exist_ok=True)
    (run.out_dir / 'timeline.jsonl').write_text('\n'.join(json.dumps(e) for e in events) + '\n', encoding='utf-8', newline='\n')
    (run.out_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8', newline='\n')
    (run.out_dir / 'timeline.md').write_text(render_markdown(summary), encoding='utf-8', newline='\n')
    return summary


def print_report(summary, out_dir):
    for check in summary['checks']:
        print(f"{'PASS' if check['passed'] else 'FAIL'} {check['name']}: {check['detail']}", flush=True)
    for kind in ('write', 'read', 'click'):
        if kind in summary['results']:
            print(f"failures during the experiment ({kind}): {summary['results'][kind]['failures_by_phase']}", flush=True)
    if 'failures_by_phase' in summary['results']:
        print(f"failures by phase: {summary['results']['failures_by_phase']}", flush=True)
    if summary['error']:
        print(f"ERROR {summary['error']}", flush=True)
    print(f"{summary['status'].upper()}: files in {out_dir}", flush=True)


def main():
    parser = argparse.ArgumentParser(description='Stop an API or kill the MongoDB primary and record what happens.')
    parser.add_argument('experiment', choices=['api', 'mongodb'])
    # Not "localhost": Windows tries IPv6 first and adds about 2 s to every request.
    parser.add_argument('--base-url', default='http://127.0.0.1:8080')
    parser.add_argument('--project', default='linqo', help='Docker Compose project name (container prefix)')
    args = parser.parse_args()
    run = Run(args.experiment, args.base_url.rstrip('/'), args.project)
    commit, dirty = git_state(run)
    try:
        {'api': api_experiment, 'mongodb': mongodb_experiment}[args.experiment](run)
    except KeyboardInterrupt:
        run.error = 'interrupted by the user (Ctrl+C)'
    except Exception as error:
        run.error = f'{type(error).__name__}: {error}'
    finally:
        try:
            stop_loads(run)
        finally:
            restore(run)
    summary = finish(run, commit, dirty)
    print_report(summary, run.out_dir)
    return 0 if summary['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
