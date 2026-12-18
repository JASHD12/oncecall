"""Operations helpers for the web API (docs/OPERATIONS.md).

uv run oncecall ops probe --url http://localhost:8000 --calls 20
uv run oncecall ops backup --db oncecall-api.db --out backup.db
uv run oncecall ops restore --backup backup.db --db oncecall-api.db
"""

from __future__ import annotations

import json
import sqlite3
import statistics
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any


def probe(
    url: str,
    calls: int = 10,
    timeout: float = 5.0,
    get: Callable[[str, float], bytes] | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """Call ``/api/health`` ``calls`` times; report how many answered ok and the median
    and worst latency in milliseconds. A failed call counts as down, never as fast."""

    def _get(u: str, t: float) -> bytes:
        with urllib.request.urlopen(u, timeout=t) as r:
            return bytes(r.read())

    fetch = get or _get
    ok, times, errors = 0, [], []
    for _ in range(calls):
        start = clock()
        try:
            body = json.loads(fetch(url.rstrip("/") + "/api/health", timeout))
            if body.get("status") == "ok":
                ok += 1
                times.append((clock() - start) * 1000)
            else:
                errors.append(f"status {body.get('status')!r}")
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}"[:120])
    return {
        "url": url,
        "calls": calls,
        "ok": ok,
        "up": ok == calls,
        "median_ms": round(statistics.median(times), 2) if times else None,
        "max_ms": round(max(times), 2) if times else None,
        "errors": errors[:5],
    }


def backup(db: Path, out: Path) -> dict[str, int]:
    """Copy the API database with SQLite's online backup (safe while the API runs);
    return the row counts of the copy."""
    out.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(db)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        src.close()
    try:
        return _counts(dst)
    finally:
        dst.close()


def restore(backup_path: Path, db: Path) -> dict[str, int]:
    """Replace the API database with a backup (stop the API first). The backup is
    checked with ``PRAGMA integrity_check`` before anything is overwritten."""
    check = sqlite3.connect(backup_path)
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError(f"{backup_path} failed the integrity check; nothing restored")
    finally:
        check.close()
    return backup(backup_path, db)


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in sorted(tables)}
