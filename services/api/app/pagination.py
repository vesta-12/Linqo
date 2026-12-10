"""Typed keyset cursors with fixed query fields; opaque positions are not credentials."""
import base64
from dataclasses import dataclass
from datetime import datetime
import json
import re

from pydantic import BeforeValidator, Field
from typing import Annotated
from .errors import ApiError
from .links import utc
from .schemas import StrictModel, LinkResponse
from .report_schemas import ReportJob


def parse_limit(value):
    if isinstance(value, str) and not re.fullmatch(r'[1-9][0-9]{0,2}', value):
        raise ValueError('Limit must be an integer')
    return value


Limit = Annotated[int, BeforeValidator(parse_limit), Field(ge=1, le=100)]


@dataclass(frozen=True)
class Position:
    timestamp: datetime
    identifier: str


def encode_cursor(position, kind, code=None):
    value = {'v':1,'kind':kind,'at':utc(position.timestamp),'id':position.identifier,'code':code}
    return base64.urlsafe_b64encode(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).decode().rstrip('=')


def decode_cursor(value, kind, code=None):
    if value is None:
        return None
    try:
        if not 1 <= len(value) <= 512 or not re.fullmatch(r'[A-Za-z0-9_-]+',value):
            raise ValueError()
        obj = json.loads(base64.urlsafe_b64decode(value+'='*((-len(value))%4)))
        if (not isinstance(obj,dict) or set(obj) != {'v','kind','at','id','code'} or type(obj['v']) is not int
                or obj['v'] != 1 or obj['kind'] != kind or obj['code'] != code):
            raise ValueError()
        pattern = r'[A-Za-z0-9]{8}' if kind == 'links' else r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}'
        if not isinstance(obj['id'],str) or not re.fullmatch(pattern,obj['id']):
            raise ValueError()
        if not isinstance(obj['at'],str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z',obj['at']):
            raise ValueError()
        timestamp = datetime.fromisoformat(obj['at'].replace('Z','+00:00'))
        position = Position(timestamp,obj['id'])
        if timestamp.microsecond % 1000 or encode_cursor(position,kind,code) != value:
            raise ValueError()
        return position
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise ApiError(422,'INVALID_REQUEST','The pagination cursor is invalid for this request.') from None


def after_query(field, position, code=None):
    query = {} if code is None else {'code':code}
    if position is not None:
        query['$or'] = [{field:{'$lt':position.timestamp}}, {field:position.timestamp,'_id':{'$lt':position.identifier}}]
    return query


class LinkPage(StrictModel):
    items: Annotated[list[LinkResponse], Field(max_length=100)]
    next_cursor: str | None
    has_more: bool
    served_by: str


class ReportPage(StrictModel):
    items: Annotated[list[ReportJob], Field(max_length=100)]
    next_cursor: str | None
    has_more: bool
    served_by: str
