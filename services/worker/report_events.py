"""Report contract 1.0, independent of the API implementation."""
import re
from datetime import date
from .events import InvalidEvent, UUID4, CODE, matches, timestamp, decode, digest

FIELDS = {'schema_version','event_type','event_id','occurred_at','correlation_id','payload'}


def validate_requested(event):
    if not isinstance(event, dict) or set(event) != FIELDS or event['schema_version'] != '1.0' or event['event_type'] != 'report.requested':
        raise InvalidEvent('report envelope')
    p = event['payload']
    if not matches(UUID4,event['event_id']) or not matches(UUID4,event['correlation_id']) or not isinstance(p,dict) or set(p) != {'job_id','code','format','requested_at'}:
        raise InvalidEvent('report identifiers or fields')
    if p['job_id'] != event['event_id'] or p['format'] != 'csv' or not matches(CODE,p['code']) or p['requested_at'] != event['occurred_at']:
        raise InvalidEvent('report identity')
    timestamp(p['requested_at'])
    return event


def validate_report(body, *, message_id, correlation_id, content_type, delivery_mode, routing_key):
    event = validate_requested(decode(body))
    if (message_id,correlation_id,content_type,delivery_mode,routing_key) != (event['event_id'],event['correlation_id'],'application/json',2,'report.requested'):
        raise InvalidEvent('report transport')
    return event


def count(value):
    return isinstance(value,int) and not isinstance(value,bool) and 0 <= value <= 2**63-1


def validate_snapshot(snapshot):
    if not isinstance(snapshot,dict) or set(snapshot) != {'code','snapshot_at','total_clicks','daily_clicks'} or not matches(CODE,snapshot['code']) or not count(snapshot['total_clicks']):
        raise InvalidEvent('snapshot fields')
    timestamp(snapshot['snapshot_at'])
    days = snapshot['daily_clicks']
    if not isinstance(days,list) or len(days)>10000:
        raise InvalidEvent('snapshot size')
    previous = ''
    total = 0
    for row in days:
        if not isinstance(row,dict) or set(row) != {'date','clicks'} or not matches(re.compile(r'\d{4}-\d{2}-\d{2}'),row['date']) or not count(row['clicks']):
            raise InvalidEvent('snapshot day')
        try:
            date.fromisoformat(row['date'])
        except ValueError:
            raise InvalidEvent('snapshot calendar date') from None
        if row['date'] <= previous:
            raise InvalidEvent('snapshot ordering')
        previous = row['date']
        total += row['clicks']
    if total != snapshot['total_clicks']:
        raise InvalidEvent('snapshot sum')
    return snapshot
