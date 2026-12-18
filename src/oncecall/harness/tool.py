"""The simulated tool the libraries protect: pays an invoice, with file ground truth.

State lives in files so that it survives the processes that call it:
``truth.jsonl`` (one line per effect) and, in ``keys`` mode, ``keys.json`` (the keys the
service has seen). A lock file serialises writers.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

#: Exit code of a child killed after the effect and before its library recorded it.
KILLED = 137


class Tool:
    """``pay(invoice_id, amount_cents, key=None)``; ``mode`` is ``no_keys`` or ``keys``."""

    def __init__(
        self, workdir: Path, mode: str = "no_keys", delay: float = 0.0, crash: bool = False
    ) -> None:
        self.dir, self.mode, self.delay, self.crash = workdir, mode, delay, crash

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        with open(self.dir / "tool.lock", "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def pay(self, invoice_id: str, amount_cents: int, key: str | None = None) -> dict[str, Any]:
        if self.delay:
            time.sleep(self.delay)  # the call is in flight: room for a concurrent caller
        with self._locked():
            keys_path = self.dir / "keys.json"
            keys = json.loads(keys_path.read_text()) if keys_path.exists() else {}
            if self.mode == "keys" and key is not None and key in keys:
                seen = keys[key]
                if seen["args"] != [invoice_id, amount_cents]:
                    raise ValueError(f"key {key} reused with other arguments")
                return {**seen["response"], "replayed": True}
            seq = len(effects(self.dir))
            line = {"seq": seq, "invoice_id": invoice_id, "amount_cents": amount_cents,
                    "pid": os.getpid()}  # fmt: skip
            with open(self.dir / "truth.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(line) + "\n")
            response = {"ok": True, "id": f"pay-{seq}", "invoice_id": invoice_id}
            if self.mode == "keys" and key is not None:
                keys[key] = {"args": [invoice_id, amount_cents], "response": response}
                keys_path.write_text(json.dumps(keys))
        if self.crash:
            os._exit(KILLED)  # killed after the effect, before the caller records it
        return response


def effects(workdir: Path, invoice_id: str | None = None) -> list[dict[str, Any]]:
    """Effects in the ground truth, optionally for one invoice."""
    path = workdir / "truth.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    return [r for r in rows if invoice_id is None or r["invoice_id"] == invoice_id]


def unreachable(workdir: Path, name: str) -> Path:
    """A store path that cannot be opened or created, even by root: its parent is a file."""
    blocker = workdir / "store-down"
    blocker.write_text("this is a file, so nothing can be created under it\n")
    return blocker / name
