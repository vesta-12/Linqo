"""Static checks of the two nginx configs (no Docker). CI's nginx checks use nginx.conf only,
while the full stack serves nginx.frontend.conf, so the shared API routing must not drift."""
import re
from pathlib import Path

import pytest

NGINX = Path(__file__).resolve().parents[2] / 'nginx'
FILES = ('nginx.conf', 'nginx.frontend.conf')
TIMEOUTS = ('proxy_connect_timeout', 'proxy_send_timeout', 'proxy_read_timeout')


def read(name):
    text = (NGINX / name).read_text(encoding='utf-8')
    return re.sub(r'\s+', ' ', re.sub(r'#[^\n]*', '', text))


def block(text, header):
    """Body of the first `header { ... }`, found by matching braces."""
    start = text.index(header)
    start = text.index('{', start) + 1
    depth, i = 1, start
    while depth:
        depth += {'{': 1, '}': -1}.get(text[i], 0)
        i += 1
    return text[start:i - 1].strip()


def locations(text):
    """(path, body) of every location block."""
    found = []
    for match in re.finditer(r'location\s+((?:[=~^*]+\s+)?\S+)\s*\{', text):
        found.append((match.group(1), block(text[match.start():], 'location')))
    return found


def api_locations(text):
    """Locations whose proxy_pass reaches api_backends, directly or through a map variable."""
    routed = {m.group(1) for m in re.finditer(r'map\s+\S+\s+\$(\w+)\s*\{[^}]*\bapi_backends\b', text)}
    result = []
    for path, body in locations(text):
        target = re.search(r'proxy_pass\s+http://(\S+?)\s*;', body)
        if target and (target.group(1) == 'api_backends' or target.group(1).lstrip('$') in routed):
            result.append((path, body))
    return result


def directive(body, name):
    match = re.search(rf'(?:^|;|\{{)\s*{name}\s+([^;]+);', body)
    return match.group(1).strip() if match else None


def test_api_backends_upstream_is_identical():
    upstreams = [block(read(name), 'upstream api_backends') for name in FILES]
    assert upstreams[0] == upstreams[1]


@pytest.mark.parametrize('name', FILES)
def test_api_locations_never_replay_requests(name):
    found = api_locations(read(name))
    assert found, 'no location proxies to api_backends'
    for path, body in found:
        assert directive(body, 'proxy_next_upstream') == 'off', path


def test_api_locations_have_the_same_timeouts_in_both_files():
    seen = {}
    for name in FILES:
        found = api_locations(read(name))
        assert found, name
        for path, body in found:
            for key in TIMEOUTS:
                value = directive(body, key)
                assert value, f'{name} {path} lacks {key}'
                seen.setdefault(key, set()).add(value)
    assert all(len(values) == 1 for values in seen.values()), seen
