"""Exercise the documented schedule without sleeping or calling the function."""
import asyncio
from pathlib import Path
from unittest.mock import Mock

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
    assert f"| Report | {result[1]} | {', '.join(map(str, delays))} |" in policy
    store.fail.assert_called_once_with("job", "token", "REPORT_RETRY_EXHAUSTED")
    store.complete.assert_not_called()
