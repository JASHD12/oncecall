"""Append-only decision log with a hash chain: each entry carries the hash of the one
before it, so editing, deleting or reordering an entry breaks ``verify``."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def _digest(prev: str, entry: dict[str, Any]) -> str:
    body = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev + body).encode("utf-8")).hexdigest()


class DecisionLog:
    """In memory, or appended to a JSON-lines file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.entries: list[dict[str, Any]] = []
        if path is not None and path.exists():
            self.entries = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln]

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else GENESIS

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        body = {k: v for k, v in entry.items() if k not in ("prev", "hash")}
        prev = self.head
        full = {**body, "prev": prev, "hash": _digest(prev, body)}
        self.entries.append(full)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(full, sort_keys=True) + "\n")
        return full


def verify(entries: list[dict[str, Any]]) -> bool:
    """True if every entry links to the one before and its hash matches its content."""
    prev = GENESIS
    for e in entries:
        body = {k: v for k, v in e.items() if k not in ("prev", "hash")}
        if e.get("prev") != prev or e.get("hash") != _digest(prev, body):
            return False
        prev = e["hash"]
    return True
