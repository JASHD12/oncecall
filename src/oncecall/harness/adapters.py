"""Adapters: how each library wraps the tool. The reference is built in; adapters for
other libraries live in ``audit/libraries/`` and are loaded by path."""

from __future__ import annotations

import importlib.util
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from oncecall.core.protocol import Flags, Offers, Record, ToolConfig
from oncecall.core.store import SQLiteStore
from oncecall.harness.tool import Tool


class Adapter(Protocol):
    """One library under test.

    ``call`` protects one call of ``tool.pay`` and returns its response, or raises when
    the library refuses. With ``store_down`` the library's store must be unreachable.
    An adapter may also define ``prepare(workdir, setting)``, run once before a case
    (for example to create a fresh database).
    """

    name: str
    settings: dict[str, str]  # setting name -> what it means

    def tool_mode(self, setting: str) -> str: ...
    def call(self, tool: Tool, workdir: Path, setting: str, key: str, args: dict[str, Any],
             store_down: bool) -> Any: ...  # fmt: skip
    def takeover_wait(self, setting: str) -> float: ...
    def expire(self, workdir: Path, setting: str) -> None: ...


class SlowStore(SQLiteStore):
    """SQLite with a fixed latency per operation, like a store across a network."""

    latency = 0.02

    def claim(self, record: Record) -> tuple[bool, Record]:
        time.sleep(self.latency)
        return super().claim(record)

    def insert(self, record: Record) -> None:
        time.sleep(self.latency)
        super().insert(record)

    def get(self, key: str) -> Record | None:
        time.sleep(self.latency)
        return super().get(key)


class GapStore(SlowStore):
    """SlowStore whose read answers late, for the seeded ``non_atomic_claim`` bug.

    That bug reads, then inserts; two callers both win only if both reads happen before
    either insert. With the answer back 0.2 s after the read, the case is decided by the
    bug and not by how promptly the CI machine schedules two processes (it once missed
    a 20 ms window).
    """

    gap = 0.2

    def get(self, key: str) -> Record | None:
        record = super().get(key)
        time.sleep(self.gap)
        return record


class DownStore(SQLiteStore):
    """Every operation fails, as when the database cannot be reached."""

    def claim(self, record: Record) -> tuple[bool, Record]:
        raise ConnectionError("store unreachable")

    def get(self, key: str) -> Record | None:
        raise ConnectionError("store unreachable")


@dataclass
class Reference:
    """The reference core through ``@once``. ``flags`` seeds one of the five bugs."""

    flags: Flags = field(default_factory=Flags)
    name: str = "reference"
    settings: dict[str, str] = field(default_factory=lambda: {
        "neither": "tool without keys or read-back: hold when unsure",
        "keys": "tool honours an idempotency key: re-send with the same key",
    })  # fmt: skip
    lease: float = 1.0

    def tool_mode(self, setting: str) -> str:
        return "keys" if setting == "keys" else "no_keys"

    def call(self, tool: Tool, workdir: Path, setting: str, key: str, args: dict[str, Any],
             store_down: bool) -> Any:  # fmt: skip
        from oncecall.once import once

        path = workdir / "reference.db"
        slow = GapStore if self.flags.non_atomic_claim else SlowStore
        store = DownStore(":memory:") if store_down else slow(path)
        offers = Offers.KEYS if setting == "keys" else Offers.NEITHER
        cfg = ToolConfig(offers, lease_seconds=self.lease, poll_seconds=0.1, resend_budget=1)
        protected = once(store, offers=offers.value, business_key=["invoice_id"], config=cfg,
                         key_argument="key" if setting == "keys" else None,
                         name="pay", flags=self.flags)(tool.pay)  # fmt: skip
        return protected(**args)

    def takeover_wait(self, setting: str) -> float:
        return self.lease + 0.5

    def expire(self, workdir: Path, setting: str) -> None:
        SQLiteStore(workdir / "reference.db").purge(before=float("inf"))


BUGS = ("no_write_ahead", "blind_retry_on_takeover", "non_atomic_claim",
        "fresh_key_after_timeout", "fail_open")  # fmt: skip


def load(spec: str) -> Adapter:
    """``reference``, ``reference+<bug>``, or ``path/to/adapter.py`` (defines ADAPTER)."""
    if spec == "reference":
        return Reference()
    if spec.startswith("reference+"):
        bug = spec.split("+", 1)[1]
        if bug not in BUGS:
            raise ValueError(f"unknown bug {bug!r}; one of {', '.join(BUGS)}")
        return Reference(Flags(**{bug: True}), name=spec)
    path = Path(spec)
    module_spec = importlib.util.spec_from_file_location(path.stem, path)
    if module_spec is None or module_spec.loader is None:
        raise ValueError(f"cannot load adapter {spec}")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    adapter: Adapter = module.ADAPTER
    return adapter
