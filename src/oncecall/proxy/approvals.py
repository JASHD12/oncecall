"""Approval queue for irreversible tools, and the operator's release of held records.

The MCP revision of 2026-07-28 lets a server ask the user for input, but clients
differ in whether they support it, so the proxy uses a queue and a command:
``oncecall pending`` lists what waits, ``oncecall approve <key>`` lets the next call
of that operation run, ``oncecall release <key> --verified ...`` resolves an
``unknown`` record after a person checked the service.
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from oncecall.core.protocol import Record, State
from oncecall.core.store import Store


class ApprovalQueue:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS oncecall_approvals (key TEXT PRIMARY KEY,"
            " tool TEXT, arguments TEXT, requested REAL, approved REAL, by TEXT)"
        )

    def request(self, key: str, tool: str, arguments: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO oncecall_approvals (key, tool, arguments, requested)"
            " VALUES (?,?,?,?) ON CONFLICT(key) DO NOTHING",
            (key, tool, json.dumps(arguments, sort_keys=True), time.time()),
        )

    def approved(self, key: str) -> bool:
        row = self.db.execute(
            "SELECT approved FROM oncecall_approvals WHERE key = ?", (key,)
        ).fetchone()
        return bool(row and row[0] is not None)

    def approve(self, key: str, by: str) -> bool:
        cur = self.db.execute(
            "UPDATE oncecall_approvals SET approved = ?, by = ? WHERE key = ?",
            (time.time(), by, key),
        )
        return cur.rowcount == 1

    def pending(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT key, tool, arguments, requested FROM oncecall_approvals"
            " WHERE approved IS NULL ORDER BY requested"
        ).fetchall()
        return [{"key": k, "tool": t, "arguments": json.loads(a), "requested": r}
                for k, t, a, r in rows]  # fmt: skip


def release(store: Store, key: str, verified: str, response: Any = None) -> Record:
    """Resolve an ``unknown`` record after a person checked the service.

    ``not_executed``: the record becomes ``failed``, so the next call runs it once.
    ``completed``: the record becomes ``done`` with ``response``, so calls replay it.
    """
    rec = store.get(key)
    if rec is None or rec.state is not State.UNKNOWN:
        raise ValueError(f"no unknown record for {key}")
    if verified == "not_executed":
        new = dataclasses.replace(rec, state=State.FAILED)
    elif verified == "completed":
        new = dataclasses.replace(rec, state=State.DONE, response=response)
    else:
        raise ValueError("verified must be not_executed or completed")
    if not store.cas(key, rec.attempt, new):
        raise RuntimeError("the record changed while releasing; try again")
    return new
