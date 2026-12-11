"""Strict click.recorded 1.0 envelope and transport validation."""
import hashlib
import json
import re
from datetime import datetime

class InvalidEvent(ValueError):
    pass

class Conflict(ValueError):
    pass

UUID4 = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
CODE = re.compile(r'[A-Za-z0-9]{8}')
UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z')

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def timestamp(value):
    if not matches(UTC, value):
        raise InvalidEvent('invalid UTC timestamp')
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise InvalidEvent('invalid calendar timestamp') from None

def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InvalidEvent('duplicate JSON key')
        result[key] = value
    return result

def reject_constant(value):
    raise InvalidEvent('nonfinite JSON number')

def decode(body):
    if len(body) > 16384:
        raise InvalidEvent('oversized message')
    try:
        return json.loads(body.decode('utf-8'), object_pairs_hook=pairs, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise InvalidEvent('invalid JSON') from None

def validate_click(body, *, message_id, correlation_id, content_type, delivery_mode, routing_key):
    event = decode(body)
    if not isinstance(event, dict) or set(event) != {'schema_version','event_type','event_id','correlation_id','occurred_at','payload'}:
        raise InvalidEvent('invalid envelope fields')
    if event['schema_version'] != '1.0' or event['event_type'] != 'click.recorded':
        raise InvalidEvent('unsupported event')
    if not matches(UUID4,event['event_id']) or not matches(UUID4,event['correlation_id']):
        raise InvalidEvent('invalid identifiers')
    payload = event['payload']
    if not isinstance(payload, dict) or set(payload) != {'code','clicked_at'} or not matches(CODE,payload['code']):
        raise InvalidEvent('invalid click payload')
    timestamp(payload['clicked_at'])
    if event['occurred_at'] != payload['clicked_at']:
        raise InvalidEvent('timestamp mismatch')
    if (message_id,correlation_id,content_type,delivery_mode,routing_key) != (event['event_id'],event['correlation_id'],'application/json',2,'click.recorded'):
        raise InvalidEvent('invalid AMQP properties')
    return event
