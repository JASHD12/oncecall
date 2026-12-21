"""What waits for a person: approvals of irreversible calls and held records.

The MCP revision of 2026-07-28 lets a server ask the user for input, but clients
differ in whether they support it, so the proxy uses a queue and a command:
``oncecall pending`` lists what waits, ``oncecall approve KEY`` lets the next call with
exactly these arguments run, ``oncecall release KEY --verified ...`` resolves an
``unknown`` record after a person checked the service. The queue lives where the
records live, in SQLite or in Postgres, so the command sees what the proxy sees.
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from oncecall.core.protocol import Record, State
from oncecall.core.store import Store, is_postgres

#: Shorter prefixes of a key are refused, so that a slip does not name another call.
SHORTEST_KEY = 12


class ApprovalQueue:
    def __init__(self, store: str | Path = ":memory:") -> None:
        self._postgres = is_postgres(str(store))
        self._db: Any
        if self._postgres:
            from oncecall.core.store_postgres import Database

            self._db = Database(str(store))
        else:
            self._db = sqlite3.connect(str(store), check_same_thread=False, isolation_level=None)
            self._db.execute("PRAGMA busy_timeout = 5000")
        self._run(
            "CREATE TABLE IF NOT EXISTS oncecall_approvals (key TEXT PRIMARY KEY,"
            " tool TEXT, arguments TEXT, requested DOUBLE PRECISION,"
            " approved DOUBLE PRECISION, by TEXT)"
        )

    def _run(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        if self._postgres:
            return self._db.run(sql.replace("?", "%s"), params)
        return self._db.execute(sql, params)

    def request(self, key: str, tool: str, arguments: dict[str, Any]) -> None:
        self._run(
            "INSERT INTO oncecall_approvals (key, tool, arguments, requested)"
            " VALUES (?,?,?,?) ON CONFLICT(key) DO NOTHING",
            (key, tool, json.dumps(arguments, sort_keys=True), time.time()),
        )

    def approved(self, key: str) -> bool:
        row = self._run("SELECT approved FROM oncecall_approvals WHERE key = ?", (key,)).fetchone()
        return bool(row and row[0] is not None)

    def approve(self, key: str, by: str) -> dict[str, Any]:
        """Approve the waiting call that ``key`` (or its start) names; returns that call."""
        waiting = {item["key"]: item for item in self.pending()}
        full = one_key(key, waiting, "call that waits for approval")
        self._run(
            "UPDATE oncecall_approvals SET approved = ?, by = ? WHERE key = ?",
            (time.time(), by, full),
        )
        return waiting[full]

    def pending(self) -> list[dict[str, Any]]:
        rows = self._run(
            "SELECT key, tool, arguments, requested FROM oncecall_approvals"
            " WHERE approved IS NULL ORDER BY requested"
        ).fetchall()
        return [{"key": k, "tool": t, "arguments": json.loads(a), "requested": r}
                for k, t, a, r in rows]  # fmt: skip

    def purge(self, before: float) -> int:
        """Delete approvals and unanswered requests from before ``before``. An approval
        must not outlive its record: the same call would then run again without a yes."""
        cur = self._run(
            "DELETE FROM oncecall_approvals WHERE COALESCE(approved, requested) < ?", (before,)
        )
        return int(cur.rowcount)


def one_key(start: str, keys: Iterable[str], what: str) -> str:
    """The one key that begins with ``start``; a ``ValueError`` that says why if not one."""
    found = [k for k in keys if k.startswith(start)]
    if start in found:
        return start
    if len(start) < SHORTEST_KEY:
        raise ValueError(f"give at least {SHORTEST_KEY} characters of the key")
    if not found:
        raise ValueError(f"no {what} has a key that starts with {start}")
    if len(found) > 1:
        raise ValueError(f"{len(found)} keys start with {start}; give more characters")
    return found[0]


def release(
    store: Store, key: str, verified: str, response: Any = None, by: str | None = None
) -> Record:
    """Resolve an ``unknown`` record after a person checked the service.

    ``not_executed``: the record becomes ``failed``, so the next call runs it once.
    ``completed``: the record becomes ``done`` with ``response``, so calls replay it.
    ``key`` may be the start of a key, if only one held record has it.
    """
    held = {r.key: r for r in store.held()}
    rec = held[one_key(key, held, "held call")]
    if verified not in ("not_executed", "completed"):
        raise ValueError("verified must be not_executed or completed")
    done = verified == "completed"
    new = dataclasses.replace(
        rec,
        state=State.DONE if done else State.FAILED,
        response=response if done else None,
        lease_until=max(rec.lease_until, time.time()),  # retention counts from now
        attempt=rec.attempt + 1,  # of two people who release at once, one wins
        note={**(rec.note or {}), "released_as": verified, "released_by": by},
    )
    if not store.cas(rec.key, rec.attempt, new):
        raise ValueError("the record changed while releasing; run `oncecall pending` again")
    return new


def tool_result(response: Any) -> dict[str, Any]:
    """An operator's answer as an MCP tool result, which later calls get to see."""
    if isinstance(response, dict) and isinstance(response.get("content"), list):
        return response
    text = "A person checked the service: this operation was completed."
    result: dict[str, Any] = {}
    if response is not None:
        text += f" Result: {json.dumps(response, ensure_ascii=False)}"
        if isinstance(response, dict):
            result["structuredContent"] = response
    return {"content": [{"type": "text", "text": text}], **result}
