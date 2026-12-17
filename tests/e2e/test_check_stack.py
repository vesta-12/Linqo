"""Unit tests for check_stack.py (no Docker, no network)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_stack  # noqa: E402

CODE = 'Ab3dE6gH'


def response(status, **body):
    return status, json.dumps(body).encode()


def test_instance_counts_for_the_expected_link():
    assert check_stack.serving_instance(response(200, code=CODE, served_by='api-1'), CODE) == 'api-1'


@pytest.mark.parametrize('result', [
    response(503, error={'code': 'DEPENDENCY_UNAVAILABLE'}, served_by='api-2'),
    response(200, code='other123', served_by='api-2'),
    (502, b'<html>Bad Gateway</html>'),
])
def test_error_or_wrong_link_never_counts(result):
    with pytest.raises(SystemExit):
        check_stack.serving_instance(result, CODE)
