"""Stores for the protocol: in memory (simulator) and SQLite. Postgres is in
``store_postgres``. Every store offers the same four operations; ``claim`` and
``cas`` must be atomic, which is what the protocol's guarantees rest on.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Protocol

from oncecall.core.protocol import Record, State


class Store(Protocol):
    def claim(self, record: Record) -> tuple[bool, Record]: ...
    def insert(self, record: Record) -> None: ...
    def get(self, key: str) -> Record | None: ...
    def cas(self, key: str, expected: int, record: Record) -> bool: ...
    def purge(self, before: float) -> int: ...
    def held(self) -> list[Record]: ...


#: States a retention purge may delete; `unknown` records never expire on their own,
#: and `claimed` or `sent` records are still in progress.
PURGEABLE = ("done", "failed")


class MemoryStore:
    """A dict; atomic because the simulator runs one action at a time."""

    def __init__(self) -> None:
        self.records: dict[str, Record] = {}

    def claim(self, record: Record) -> tuple[bool, Record]:
        current = self.records.get(record.key)
        if current is not None:
            return False, current
        self.records[record.key] = record
        return True, record

    def insert(self, record: Record) -> None:
        self.records[record.key] = record

    def get(self, key: str) -> Record | None:
        return self.records.get(key)

    def cas(self, key: str, expected: int, record: Record) -> bool:
        current = self.records.get(key)
        if current is None or current.attempt != expected:
            return False
        self.records[key] = record
        return True

    def purge(self, before: float) -> int:
        """Delete finished records whose last lease ended before ``before``."""
        old = [
            k
            for k, r in self.records.items()
            if r.state.value in PURGEABLE and r.lease_until < before
        ]
        for k in old:
            del self.records[k]
        return len(old)

    def held(self) -> list[Record]:
        """The records that wait for a person, oldest first."""
        return sorted((r for r in self.records.values() if r.state is State.UNKNOWN), key=_age)


def _age(r: Record) -> float:
    return r.sent_at or 0.0


def is_postgres(spec: str) -> bool:
    """Whether a store setting is a Postgres address; anything else is a SQLite path."""
    return spec.startswith(("postgresql://", "postgres://"))


COLUMNS = (
    "key",
    "request_hash",
    "state",
    "attempt",
    "lease_until",
    "downstream_key",
    "response",
    "sent_at",
    "note",
)


def to_row(r: Record) -> tuple[Any, ...]:
    return (
        r.key,
        r.request_hash,
        r.state.value,
        r.attempt,
        r.lease_until,
        r.downstream_key,
        json.dumps(r.response),
        r.sent_at,
        json.dumps(r.note) if r.note is not None else None,
    )


def from_row(row: Any) -> Record:
    key, rh, state, attempt, lease, dk, response, sent_at, note = row
    return Record(
        key,
        rh,
        State(state),
        int(attempt),
        float(lease),
        dk,
        json.loads(response) if response is not None else None,
        float(sent_at) if sent_at is not None else None,
        json.loads(note) if note is not None else None,
    )


class SQLiteStore:
    """One table; ``INSERT ... ON CONFLICT DO NOTHING`` claims, ``UPDATE ... WHERE
    attempt = ?`` is the compare-and-swap. Safe across threads of one process and
    across processes sharing the file (SQLite serialises writers)."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA busy_timeout = 5000")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS oncecall_records ("
            " key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, state TEXT NOT NULL,"
            " attempt INTEGER NOT NULL, lease_until REAL NOT NULL, downstream_key TEXT,"
            " response TEXT, sent_at REAL, note TEXT)"
        )
        self._add_note()

    def _add_note(self) -> None:
        """A store made by version 0.1.0 has no ``note`` column yet."""
        have = {row[1] for row in self.db.execute("PRAGMA table_info(oncecall_records)")}
        if "note" not in have:
            try:
                self.db.execute("ALTER TABLE oncecall_records ADD COLUMN note TEXT")
            except sqlite3.OperationalError as exc:  # another process was faster
                if "duplicate column" not in str(exc):
                    raise

    def claim(self, record: Record) -> tuple[bool, Record]:
        with self._lock:
            cur = self.db.execute(
                f"INSERT INTO oncecall_records ({', '.join(COLUMNS)}) VALUES (?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(key) DO NOTHING",
                to_row(record),
            )
            if cur.rowcount == 1:
                return True, record
            current = self.get(record.key)
        if current is None:  # deleted between the two statements: never by this code
            raise RuntimeError("record vanished during claim")
        return False, current

    def insert(self, record: Record) -> None:
        with self._lock:
            self.db.execute(
                f"INSERT OR REPLACE INTO oncecall_records ({', '.join(COLUMNS)})"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                to_row(record),
            )

    def get(self, key: str) -> Record | None:
        row = self.db.execute(
            f"SELECT {', '.join(COLUMNS)} FROM oncecall_records WHERE key = ?", (key,)
        ).fetchone()
        return from_row(row) if row else None

    def cas(self, key: str, expected: int, record: Record) -> bool:
        with self._lock:
            cur = self.db.execute(
                "UPDATE oncecall_records SET request_hash=?, state=?, attempt=?, lease_until=?,"
                " downstream_key=?, response=?, sent_at=?, note=? WHERE key=? AND attempt=?",
                (*to_row(record)[1:], key, expected),
            )
            return cur.rowcount == 1

    def purge(self, before: float) -> int:
        """Delete finished records whose last lease ended before ``before``."""
        with self._lock:
            cur = self.db.execute(
                "DELETE FROM oncecall_records WHERE state IN (?, ?) AND lease_until < ?",
                (*PURGEABLE, before),
            )
            return int(cur.rowcount)

    def held(self) -> list[Record]:
        """The records that wait for a person, oldest first."""
        rows = self.db.execute(
            f"SELECT {', '.join(COLUMNS)} FROM oncecall_records WHERE state = ? ORDER BY sent_at",
            (State.UNKNOWN.value,),
        ).fetchall()
        return [from_row(row) for row in rows]
