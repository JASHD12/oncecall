"""Postgres store (psycopg 3). Claim is ``INSERT ... ON CONFLICT DO NOTHING``; the
compare-and-swap is ``UPDATE ... WHERE attempt = %s``; both run in autocommit, so
each is one atomic statement. Install with ``pip install oncecall-mcp[postgres]``."""

from __future__ import annotations

from typing import Any

from oncecall.core.protocol import Record
from oncecall.core.store import COLUMNS, PURGEABLE, from_row, to_row

DDL = (
    "CREATE TABLE IF NOT EXISTS oncecall_records ("
    " key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, state TEXT NOT NULL,"
    " attempt INTEGER NOT NULL, lease_until DOUBLE PRECISION NOT NULL,"
    " downstream_key TEXT, response TEXT, sent_at DOUBLE PRECISION)"
)


class PostgresStore:
    """One connection per store; give each thread or worker its own store."""

    def __init__(self, url: str) -> None:
        import psycopg

        self.conn: Any = psycopg.connect(url, autocommit=True)
        self.conn.execute(DDL)

    def close(self) -> None:
        self.conn.close()

    def claim(self, record: Record) -> tuple[bool, Record]:
        cols = ", ".join(COLUMNS)
        cur = self.conn.execute(
            f"INSERT INTO oncecall_records ({cols}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (key) DO NOTHING",
            to_row(record),
        )
        if cur.rowcount == 1:
            return True, record
        current = self.get(record.key)
        if current is None:
            raise RuntimeError("record vanished during claim")
        return False, current

    def insert(self, record: Record) -> None:
        cols = ", ".join(COLUMNS)
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS[1:])
        self.conn.execute(
            f"INSERT INTO oncecall_records ({cols}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
            f" ON CONFLICT (key) DO UPDATE SET {sets}",
            to_row(record),
        )

    def get(self, key: str) -> Record | None:
        row = self.conn.execute(
            f"SELECT {', '.join(COLUMNS)} FROM oncecall_records WHERE key = %s", (key,)
        ).fetchone()
        return from_row(row) if row else None

    def cas(self, key: str, expected: int, record: Record) -> bool:
        cur = self.conn.execute(
            "UPDATE oncecall_records SET request_hash=%s, state=%s, attempt=%s,"
            " lease_until=%s, downstream_key=%s, response=%s, sent_at=%s"
            " WHERE key=%s AND attempt=%s",
            (*to_row(record)[1:], key, expected),
        )
        return bool(cur.rowcount == 1)

    def purge(self, before: float) -> int:
        """Delete finished records whose last lease ended before ``before``."""
        cur = self.conn.execute(
            "DELETE FROM oncecall_records WHERE state IN (%s, %s) AND lease_until < %s",
            (*PURGEABLE, before),
        )
        return int(cur.rowcount)
