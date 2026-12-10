"""Stateless report.generate handler; no MongoDB or RabbitMQ credentials."""
import csv
import hashlib
import io
import json
from worker.events import InvalidEvent, UUID4, matches, timestamp, digest, pairs, reject_constant
from worker.report_events import validate_snapshot, FIELDS

MAX_BODY = 1024 * 1024
MAX_CSV = 4 * 1024 * 1024


def parse(body):
    if len(body) > MAX_BODY:
        raise InvalidEvent('oversized invocation')
    try:
        event = json.loads(body.decode('utf-8'), object_pairs_hook=pairs, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise InvalidEvent('invalid JSON') from None
    if not isinstance(event, dict) or set(event) != FIELDS or event['schema_version'] != '1.0' or event['event_type'] != 'report.generate':
        raise InvalidEvent('invocation envelope')
    if not matches(UUID4, event['event_id']) or not matches(UUID4, event['correlation_id']):
        raise InvalidEvent('identifiers')
    timestamp(event['occurred_at'])
    p = event['payload']
    if not isinstance(p, dict) or set(p) != {'job_id', 'format', 'snapshot', 'snapshot_hash'} or p['job_id'] != event['event_id'] or p['format'] != 'csv':
        raise InvalidEvent('payload')
    snapshot = validate_snapshot(p['snapshot'])
    if p['snapshot_hash'] != digest(snapshot):
        raise InvalidEvent('snapshot hash')
    return event


def render(event):
    p = event['payload']; snapshot = p['snapshot']; job = p['job_id']
    out = io.StringIO(newline='')
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['job_id','code','snapshot_at','date','clicks','total_clicks'])
    for row in snapshot['daily_clicks'] or [{'date':'','clicks':0}]:
        writer.writerow([job,snapshot['code'],snapshot['snapshot_at'],row['date'],row['clicks'],snapshot['total_clicks']])
    data = out.getvalue().encode('utf-8')
    if len(data) > MAX_CSV:
        raise InvalidEvent('CSV size')
    return data, {'schema_version':'1.0','job_id':job,'status':'completed','object_key':f'reports/{job}.csv','content_type':'text/csv','size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'snapshot_hash':p['snapshot_hash']}
