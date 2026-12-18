"""T188: the weekly traffic record keeps every day GitHub has shown (scripts/traffic.py)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("traffic", ROOT / "scripts/traffic.py")
assert spec and spec.loader
tr = importlib.util.module_from_spec(spec)
sys.modules["traffic"] = tr
spec.loader.exec_module(tr)


def fetch(days: dict[str, int], referrer: str = "github.com") -> dict:
    rows = [{"timestamp": f"{d}T00:00:00Z", "count": n, "uniques": 1} for d, n in days.items()]
    return {
        "views": {"count": sum(days.values()), "uniques": 1, "views": rows},
        "clones": {"count": 0, "uniques": 0, "clones": rows[:1]},
        "referrers": [{"referrer": referrer, "count": 1, "uniques": 1}],
        "paths": [],
    }


def test_days_outside_the_window_are_kept_and_newer_counts_win() -> None:
    first = tr.merge({}, fetch({"2027-01-01": 3, "2027-01-02": 1}), "o/r", "2027-01-03")
    second = tr.merge(first, fetch({"2027-01-02": 5, "2027-01-09": 2}), "o/r", "2027-01-10")
    assert second["days"]["2027-01-01"]["views"] == 3  # no longer returned, kept
    assert second["days"]["2027-01-02"]["views"] == 5  # the newer fetch wins
    assert second["days"]["2027-01-09"]["views_unique"] == 1
    assert [s["fetched"] for s in second["snapshots"]] == ["2027-01-03", "2027-01-10"]


def test_a_second_run_on_the_same_day_replaces_its_snapshot() -> None:
    once = tr.merge({}, fetch({"2027-01-01": 1}, "a.example"), "o/r", "2027-01-03")
    twice = tr.merge(once, fetch({"2027-01-01": 1}, "b.example"), "o/r", "2027-01-03")
    assert len(twice["snapshots"]) == 1
    assert twice["snapshots"][0]["referrers"][0]["referrer"] == "b.example"


def test_without_a_token_nothing_is_written(tmp_path: Path, monkeypatch, capsys) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("ONCECALL_TRAFFIC_TOKEN", raising=False)
    store = tmp_path / "traffic.json"
    assert tr.main(["--repo", "o/r", "--store", str(store)]) == 0
    assert not store.exists() and "H28" in capsys.readouterr().out


def test_a_saved_fetch_is_merged_into_the_store(tmp_path: Path) -> None:
    saved = tmp_path / "fetched.json"
    saved.write_text(json.dumps(fetch({"2027-01-01": 4})))
    store = tmp_path / "traffic.json"
    args = ["--repo", "o/r", "--store", str(store), "--fetched", str(saved), "--date", "2027-01-02"]
    assert tr.main(args) == 0
    assert json.loads(store.read_text())["days"]["2027-01-01"]["views"] == 4


@pytest.mark.skipif(not (ROOT / "audit" / "export.toml").exists(), reason="the private tree only")
def test_the_workflow_stays_private_and_waits_for_the_token() -> None:
    rules = (ROOT / "audit/export.toml").read_text()
    assert '".github/workflows/traffic.yml"' in rules
    wf = (ROOT / ".github/workflows/traffic.yml").read_text()
    assert "ONCECALL_TRAFFIC_TOKEN" in wf and "schedule:" in wf
    assert "contents: write" in wf and "administration" not in wf
