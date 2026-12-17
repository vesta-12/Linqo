"""Exercise the documented schedule without sleeping or calling the function."""
import asyncio
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.check_contract_snapshots import check_transport
from worker import report_consumer


def test_report_policy_matches_executed_backoff(monkeypatch):
    policy = (Path(__file__).parents[2] / "api/messages.md").read_text(encoding="utf-8")
    delays = []
    store = Mock()
    store.freeze.side_effect = TimeoutError()

    async def wait(seconds):
        delays.append(seconds)

    monkeypatch.setattr(report_consumer.asyncio, "sleep", wait)
    result = asyncio.run(report_consumer.process_claim(store, {"event_id": "job"}, "token"))
    assert result == ("retry_exhausted", 6)
    assert store.record_attempt.call_count == 6
    assert delays == [1, 5, 15, 30, 60]
    assert f'up to {sum(delays)} seconds of scheduled waits' in policy
    assert f"| Report | {result[1]} | {', '.join(map(str, delays))} |" in policy
    store.fail.assert_called_once_with("job", "token", "REPORT_RETRY_EXHAUSTED")
    store.complete.assert_not_called()


def test_policy_only_changes_must_preserve_transport():
    policy = (Path(__file__).parents[2] / "api/messages.md").read_text(encoding="utf-8")
    check_transport(policy, policy)
    for source, replacement, field in (
        ("linqo.clicks.v1", "other.queue", "topology"),
        ("10 clicks and 1 report", "10 clicks and 2 reports", "prefetch"),
        ("linqo_attempts", "other_header", "dead-letter headers"),
    ):
        with pytest.raises(SystemExit, match=field):
            check_transport(policy, policy.replace(source, replacement))
