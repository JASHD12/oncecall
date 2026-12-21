"""Postgres store (psycopg 3). Claim is ``INSERT ... ON CONFLICT DO NOTHING``; the
compare-and-swap is ``UPDATE ... WHERE attempt = %s``; both run in autocommit, so
each is one atomic statement. Install with ``pip install oncecall-mcp[postgres]``."""

from __future__ import annotations

from typing import Any

from oncecall.core.protocol import Record, State
from oncecall.core.store import COLUMNS, PURGEABLE, from_row, to_row

DDL = (
    "CREATE TABLE IF NOT EXISTS oncecall_records ("
    " key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, state TEXT NOT NULL,"
    " attempt INTEGER NOT NULL, lease_until DOUBLE PRECISION NOT NULL,"
    " downstream_key TEXT, response TEXT, sent_at DOUBLE PRECISION,"
    " note TEXT)"
)
HAS_NOTE = (
    "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema()"
    " AND table_name = 'oncecall_records' AND column_name = 'note'"
)


class Database:
    """One connection. After a broken one, the next statement opens a new one; the
    statement that failed is not repeated, because it may have reached the server."""

    def __init__(self, url: str) -> None:
        self._url = url
        self.conn: Any = self._open()

    def _open(self) -> Any:
        import psycopg

        return psycopg.connect(self._url, autocommit=True)

    def run(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        if self.conn.closed:
            self.conn = self._open()
        return self.conn.execute(sql, params)

    def close(self) -> None:
        self.conn.close()


class PostgresStore(Database):
    """One connection per store; give each thread or worker its own store."""

    def __init__(self, url: str) -> None:
        super().__init__(url)
        self.run(DDL)
        # A store made by version 0.1.0 has no such column. Looked up first, because
        # ALTER TABLE locks the table even when there is nothing to add.
        if self.run(HAS_NOTE).fetchone() is None:
            self.run("ALTER TABLE oncecall_records ADD COLUMN IF NOT EXISTS note TEXT")

    def claim(self, record: Record) -> tuple[bool, Record]:
        cols = ", ".join(COLUMNS)
        cur = self.run(
            f"INSERT INTO oncecall_records ({cols}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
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
        self.run(
            f"INSERT INTO oncecall_records ({cols}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
            f" ON CONFLICT (key) DO UPDATE SET {sets}",
            to_row(record),
        )

    def get(self, key: str) -> Record | None:
        row = self.run(
            f"SELECT {', '.join(COLUMNS)} FROM oncecall_records WHERE key = %s", (key,)
        ).fetchone()
        return from_row(row) if row else None

    def cas(self, key: str, expected: int, record: Record) -> bool:
        cur = self.run(
            "UPDATE oncecall_records SET request_hash=%s, state=%s, attempt=%s,"
            " lease_until=%s, downstream_key=%s, response=%s, sent_at=%s, note=%s"
            " WHERE key=%s AND attempt=%s",
            (*to_row(record)[1:], key, expected),
        )
        return bool(cur.rowcount == 1)

    def purge(self, before: float) -> int:
        """Delete finished records whose last lease ended before ``before``."""
        cur = self.run(
            "DELETE FROM oncecall_records WHERE state IN (%s, %s) AND lease_until < %s",
            (*PURGEABLE, before),
        )
        return int(cur.rowcount)

    def held(self) -> list[Record]:
        """The records that wait for a person, oldest first."""
        rows = self.run(
            f"SELECT {', '.join(COLUMNS)} FROM oncecall_records WHERE state = %s ORDER BY sent_at",
            (State.UNKNOWN.value,),
        ).fetchall()
        return [from_row(row) for row in rows]
