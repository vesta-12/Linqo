"""Demo safety/contract regressions without connecting to any running database."""

from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io, csv, json
from pathlib import Path
from copy import deepcopy
import pytest

spec = spec_from_file_location(
    "linqo_demo_seed", Path(__file__).resolve().parents[2] / "scripts/seed_demo_data.py"
)
seed = module_from_spec(spec)
spec.loader.exec_module(seed)
ANCHOR = datetime(2026, 12, 11, 12, 0, 0, 123000, tzinfo=timezone.utc)


def test_demo_recipe_is_stable_and_utc_analytics_are_coherent():
    docs, objects = seed.recipe(ANCHOR)
    assert (docs, objects) == seed.recipe(ANCHOR)
    assert len(docs["links"]) == 25 and len({r["_id"] for r in docs["links"]}) == 25
    assert {r["status"] for r in docs["report_jobs"]} == {
        "pending",
        "processing",
        "completed",
        "failed",
    }
    for total in docs["link_totals"]:
        days = [d for d in docs["daily_counts"] if d["code"] == total["_id"]]
        assert sum(d["clicks"] for d in days) == total["total_clicks"]
        assert [d["date"] for d in days] == sorted({d["date"] for d in days})
        assert all(
            0 <= (ANCHOR.date() - datetime.fromisoformat(d["date"]).date()).days < 30
            for d in days
        )
    assert all(seed.intact(row) for rows in docs.values() for row in rows)
    for report in docs["report_jobs"]:
        if report["status"] == "completed":
            total = next(
                row for row in docs["link_totals"] if row["_id"] == report["code"]
            )
            assert (
                total["last_processed_at"]
                <= report["snapshot_at"]
                <= report["completed_at"]
            )
    assert not any(r["code"] == "Dm6A0025" for r in docs["daily_counts"])


def test_fixture_csv_matches_the_exact_snapshot_and_checksum():
    docs, objects = seed.recipe(ANCHOR)
    for report in docs["report_jobs"]:
        if report["status"] != "completed":
            continue
        blob = objects[report["object_key"]]["body"]
        assert (
            blob.endswith(b"\n")
            and b"\r" not in blob
            and not blob.startswith(b"\xef\xbb\xbf")
        )
        assert (
            len(blob) == report["size_bytes"]
            and hashlib.sha256(blob).hexdigest() == report["sha256"]
        )
        rows = list(csv.DictReader(io.StringIO(blob.decode())))
        assert (
            sum(int(row["clicks"]) for row in rows)
            == report["snapshot"]["total_clicks"]
        )
        assert all(
            row["snapshot_at"] == report["snapshot"]["snapshot_at"]
            and row["code"] == report["code"]
            for row in rows
        )
        assert (
            report["snapshot_hash"]
            == hashlib.sha256(
                json.dumps(
                    report["snapshot"],
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode()
            ).hexdigest()
        )


@pytest.mark.parametrize(
    "foreign",
    [
        {"_id": "Dm6A0001", "original_url": "https://user.example"},
        {"_id": "Dm6A0001", "_demo": {"owner": seed.OWNER, "digest": "wrong"}},
    ],
)
def test_reserved_identity_never_adopts_or_overwrites_foreign_or_modified_data(foreign):
    expected = seed.recipe(ANCHOR)[0]["links"][0]
    with pytest.raises(seed.DemoError):
        seed.require_same(foreign, expected)
    modified = deepcopy(expected)
    modified["original_url"] = "https://changed.example"
    with pytest.raises(seed.DemoError):
        seed.require_same(modified, expected)


def test_foreign_or_modified_object_is_not_adopted():
    expected = {"sha256": "a" * 64}
    for actual in [
        {"metadata": {}, "sha256": "a" * 64},
        {"metadata": {"linqo-demo-owner": seed.OWNER}, "sha256": "b" * 64},
    ]:
        with pytest.raises(seed.DemoError):
            seed.check_object(actual, expected)


def test_production_project_and_non_loopback_endpoint_are_refused(monkeypatch):
    def no_docker(*args):
        raise AssertionError("Unsafe input reached Docker")

    monkeypatch.setattr(seed, "docker", no_docker)
    with pytest.raises(seed.DemoError):
        seed.inspect_preview("linqo-production", "http://127.0.0.1:8080")
    with pytest.raises(seed.DemoError):
        seed.inspect_preview("linqo-b5-1234567890", "https://example.com")


def test_cleanup_preserves_demo_link_and_analytics_referenced_by_a_user_report():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    docs, _ = seed.recipe(ANCHOR)
    docs = {name: rows[:1] for name, rows in docs.items()}
    code = docs["links"][0]["_id"]
    collections = {
        name: SimpleNamespace(
            find_one=AsyncMock(return_value=rows[0]),
            delete_one=AsyncMock(return_value=SimpleNamespace(deleted_count=1)),
        )
        for name, rows in docs.items()
    }
    collections["report_jobs"].distinct = AsyncMock(return_value=[code])

    class Database:
        report_jobs = collections["report_jobs"]

        def __getitem__(self, name):
            return collections[name]

    result = asyncio.run(seed.cleanup(Database(), None, "test", docs, {}))
    for name in ["links", "link_totals", "daily_counts"]:
        collections[name].delete_one.assert_not_awaited()
    collections["report_jobs"].delete_one.assert_awaited_once()
    assert result["retained"] == 3
