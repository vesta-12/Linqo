"""Unit tests for the pure derivation functions of failure_experiments.py (no Docker, no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import failure_experiments as fx  # noqa: E402


def event(kind, start, ok=True, duration=10, status=None, error=None, **extra):
    """A timeline row as build_timeline would make it."""
    status = status if status is not None or error else (200 if ok else 503)
    return {'at': f't{start}', 'elapsed_ms': start, 'kind': kind, 'duration_ms': duration,
            'ok': ok, 'status': status, 'error': error, **extra}


def steady(kind, first, last, step=100):
    return [event(kind, ms) for ms in range(first, last + 1, step)]


def test_outage_without_failures():
    result = fx.outage(steady('write', -1000, 2000))
    assert result['failures'] == 0
    assert result['recovered'] is True
    assert result['duration_ms'] == 0


def test_outage_with_one_gap():
    events = steady('write', -1000, 500) + [event('write', 600, ok=False), event('write', 800, ok=False, error='TimeoutError')]
    events += steady('write', 5000, 5500)
    result = fx.outage(events)
    assert result['failures'] == 2
    assert result['last_success_before_ms'] == 510      # the success that finished last before 600
    assert result['first_success_after_ms'] == 5010     # finish time of the first success after the failure
    assert result['duration_ms'] == 5010 - 510
    assert result['recovered'] is True


def test_outage_never_recovered():
    events = steady('write', -1000, 500) + [event('write', 600, ok=False), event('write', 900, ok=False)]
    result = fx.outage(events)
    assert result['recovered'] is False
    assert result['duration_ms'] is None
    assert result['first_success_after_ms'] is None


def test_failures_before_the_failure_command_are_not_part_of_the_outage():
    events = [event('write', -500, ok=False)] + steady('write', 0, 300)
    assert fx.outage(events)['failures'] == 0


def test_failures_grouped_by_phase_status_and_exception():
    events = [event('request', -50, ok=False, status=502),
              event('request', 100, ok=False, status=502), event('request', 200, ok=False, status=502),
              event('request', 300, ok=False, error='TimeoutError'), event('request', 400),
              event('request', 5000, ok=False, status=503)]
    grouped = fx.failures_by_phase(events, restart_ms=4000)
    assert grouped['baseline'] == {'502': 1}
    assert grouped['failure'] == {'502': 2, 'TimeoutError': 1}
    assert grouped['after_restart'] == {'503': 1}


def test_phase_is_decided_by_start_time_and_spanning_requests_are_listed():
    long_request = event('request', -200, ok=False, duration=1000, error='TimeoutError')
    assert fx.phase_of(long_request['elapsed_ms'], 4000) == 'baseline'
    rows = fx.spanning([long_request, event('request', -500, duration=100), event('request', 10)])
    assert len(rows) == 1
    assert rows[0]['started_ms'] == -200 and rows[0]['ended_ms'] == 800
    assert rows[0]['counted_in_phase'] == 'baseline'


def test_failure_edges_first_and_last():
    events = [event('r', 100), event('r', 200, ok=False), event('r', 300), event('r', 400, ok=False), event('r', 500)]
    first, last = fx.failure_edges(events)
    assert (first['elapsed_ms'], last['elapsed_ms']) == (200, 400)
    assert fx.failure_edges([event('r', 100)]) == (None, None)


def test_longest_gap_without_success_between_two_successes():
    events = [event('r', 0), event('r', 1000), event('r', 7000), event('r', 7500)]
    gap = fx.longest_gap(events, 0, 8000)
    assert gap['gap_ms'] == 7010 - 1010
    assert (gap['from_ms'], gap['to_ms']) == (1010, 7010)


def test_longest_gap_counts_the_edges_of_the_window():
    gap = fx.longest_gap([event('r', 4000)], 0, 9000)
    assert gap['gap_ms'] == 4990      # from the last success (4010) to the end of the window


def test_longest_gap_with_no_success_is_the_whole_window():
    gap = fx.longest_gap([], 0, 12000)
    assert gap == {'gap_ms': 12000, 'from_ms': 0, 'to_ms': 12000}


def test_click_bounds():
    assert fx.click_bounds(10, 2, 10)['within_bounds'] is True     # no uncertain click was counted
    assert fx.click_bounds(10, 2, 12)['within_bounds'] is True     # both uncertain clicks were counted
    assert fx.click_bounds(10, 2, 9)['within_bounds'] is False     # an acknowledged click was lost
    assert fx.click_bounds(10, 2, 13)['within_bounds'] is False    # a click was counted twice
    assert fx.click_bounds(10, 0, None)['within_bounds'] is False  # analytics never answered


def test_timeline_is_ordered_and_zero_is_the_failure_command():
    raw = [{'t': 105.0, 'at': 'c', 'kind': 'read', 'dur': 0.25, 'ok': True},
           {'t': 100.0, 'at': 'a', 'kind': 'mark', 'label': 'failure_command'},
           {'t': 95.0, 'at': 'b', 'kind': 'read', 'dur': 0.5, 'ok': True}]
    rows = fx.build_timeline(raw, zero=100.0)
    assert [r['at'] for r in rows] == ['b', 'a', 'c']
    assert [r['elapsed_ms'] for r in rows] == [-5000, 0, 5000]
    assert rows[0]['duration_ms'] == 500 and 'duration_ms' not in rows[1]
    assert list(rows[0])[:3] == ['at', 'elapsed_ms', 'kind']
    assert 't' not in rows[0] and 'dur' not in rows[0]


def test_state_changes_ignore_the_first_value():
    statuses = [event('status', ms, system=s) for ms, s in [(0, 'up'), (1000, 'up'), (2000, 'degraded'), (3000, 'up')]]
    changes = fx.state_changes(statuses, 'system')
    assert [(c['elapsed_ms'], c['from'], c['to']) for c in changes] == [(2000, 'up', 'degraded'), (3000, 'degraded', 'up')]


def test_last_and_first_event_helpers():
    events = [event('r', -300, served_by='api-1'), event('r', -100, served_by='api-1'), event('r', 50, served_by='api-1'),
              event('r', 9000, served_by='api-1')]
    assert fx.last_event(events, lambda e: e['served_by'] == 'api-1', 0)['elapsed_ms'] == -100
    assert fx.first_event(events, lambda e: e['served_by'] == 'api-1', 5000)['elapsed_ms'] == 9000
    assert fx.first_event(events, lambda e: e['served_by'] == 'api-2', 0) is None


def test_status_fields_keep_only_facts():
    data = {'status': 'degraded', 'components': [
        {'name': 'mongodb', 'status': 'down', 'details': {'primary': None, 'majority_write': False}},
        {'name': 'rabbitmq', 'status': 'up', 'details': {'clicks_queued': 4, 'reports_queued': 1, 'dead_letters': 0}}]}
    fields = fx.status_fields(data)
    assert fields['system'] == 'degraded'
    assert fields['components'] == {'mongodb': 'down', 'rabbitmq': 'up'}
    assert (fields['clicks_queued'], fields['dead_letters'], fields['majority_write']) == (4, 0, False)


def test_parse_hello():
    line = '{"writable":false,"secondary":true,"primary":"mongo3:27017","setVersion":1,"electionId":null}'
    assert fx.parse_hello('noise\n' + line) == {'role': 'secondary', 'primary': 'mongo3', 'election_id': None, 'set_version': 1}
    assert fx.parse_hello('{"writable":true,"primary":"mongo1:27017","electionId":"abc"}')['role'] == 'primary'
    assert fx.parse_hello('MongoNetworkError') is None


def test_max_value_and_value_at_edge():
    statuses = [event('status', ms, clicks_queued=q, dead_letters=d)
                for ms, q, d in [(-1000, 0, 0), (1000, 7, None), (2000, 3, 1)]]
    assert fx.max_value(statuses, 'clicks_queued') == 7
    assert fx.value_at_edge(statuses, 'dead_letters', before_ms=0) == 0
    assert fx.value_at_edge(statuses, 'dead_letters') == 1
