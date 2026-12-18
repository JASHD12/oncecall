"""Operations helpers: the probe counts failures as down; backup and restore round-trip."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from oncecall import ops


def test_probe_reports_up_and_latency() -> None:
    ticks = iter([0.0, 0.010, 1.0, 1.020])
    r = ops.probe("http://x", 2, get=lambda u, t: b'{"status": "ok"}', clock=lambda: next(ticks))
    assert r["up"] and r["ok"] == 2 and r["median_ms"] == pytest.approx(15.0)


def test_probe_counts_errors_as_down() -> None:
    def broken(url: str, timeout: float) -> bytes:
        raise ConnectionError("refused")

    r = ops.probe("http://x", 3, get=broken)
    assert not r["up"] and r["ok"] == 0 and r["median_ms"] is None
    assert "ConnectionError" in r["errors"][0]


def test_backup_and_restore_round_trip(tmp_path: Path) -> None:
    db = tmp_path / "api.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE runs (id TEXT PRIMARY KEY, trace TEXT)")
        c.execute("INSERT INTO runs VALUES ('a', ?)", (json.dumps({"effects": 2}),))
    assert ops.backup(db, tmp_path / "b.db") == {"runs": 1}
    with sqlite3.connect(db) as c:
        c.execute("DELETE FROM runs")
    assert ops.restore(tmp_path / "b.db", db) == {"runs": 1}


def test_restore_refuses_a_damaged_backup(tmp_path: Path) -> None:
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database" * 100)
    with pytest.raises(sqlite3.DatabaseError):
        ops.restore(bad, tmp_path / "api.db")
    assert not (tmp_path / "api.db").exists()
