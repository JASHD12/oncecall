"""Proxy configuration (TOML).

```toml
mode = "enforce"            # or "observe": decide and log, but always forward
store = "oncecall.db"       # SQLite file; "postgresql://..." for Postgres
log = "decisions.jsonl"     # hash-chained decision log (optional)
tenant = "default"          # scope of keys when a tool's scope is "tenant"
retention_days = 90         # delete finished records after this time (default: keep all)

[tool.pay_invoice]
offers = "keys"             # keys | read_back | neither
business_key = ["invoice_id"]
key_argument = "idempotency_key"   # the argument that carries the downstream key
rejected_text = ["*insufficient funds*"]   # answers that prove nothing happened
error_means = "ambiguous"   # any other error: ambiguous (it may have acted) | not_executed
irreversible = false        # true: the first call waits for `oncecall approve`
lease_seconds = 30
in_flight_bound = 10

[tool.pay_invoice.read_back]       # with offers = "read_back"
tool = "lookup"
arguments = { tool = "pay_invoice", reference = "{invoice_id}" }
found_text = ["*paid on*"]             # only needed when the answer is not a plain
not_found_text = ["No payment found*"]     # list, count, null, true or false
```

In a text template ``*`` stands for anything and ``{name}`` for an argument of the call;
it is compared with the whole text, ignoring case. Name a tool's ordinary refusals in
``rejected_text``: with ``keys`` or ``neither``, every other error is held for a person.

After ``retention_days`` a call counts as new, so choose a longer time than an agent may
take to retry. Held calls and calls in progress are never deleted.

Tools that are not listed pass through untouched.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from oncecall.core.protocol import Offers, ToolConfig


@dataclass(frozen=True)
class ProtectedTool:
    name: str
    protocol: ToolConfig
    business_key: list[str] = field(default_factory=list)
    scope: str = "tenant"
    key_argument: str | None = None
    error_means: str = "ambiguous"
    irreversible: bool = False
    read_back: dict[str, Any] | None = None
    rejected_text: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ProxyConfig:
    mode: str = "enforce"
    store: str = ":memory:"
    log: str | None = None
    tenant: str = "default"
    tools: dict[str, ProtectedTool] = field(default_factory=dict)
    retention_days: float | None = None
    #: Where the config was read from, for the commands that a refusal prints.
    path: str | None = None


def _texts(tool: str, table: dict[str, Any], name: str) -> list[str]:
    value = table.get(name, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{tool}: {name} must be a list of texts")
    return value


def parse(data: dict[str, Any]) -> ProxyConfig:
    mode = data.get("mode", "enforce")
    if mode not in ("enforce", "observe"):
        raise ValueError(f"mode must be enforce or observe, not {mode!r}")
    keep = data.get("retention_days")
    if keep is not None and (isinstance(keep, bool) or not isinstance(keep, int | float)):
        raise ValueError("retention_days must be a number")
    if keep is not None and keep < 1:
        raise ValueError("retention_days must be at least 1; leave it out to keep all records")
    tools = {}
    for name, t in data.get("tool", {}).items():
        if t.get("offers", "neither") not in list(Offers):
            raise ValueError(f"{name}: offers must be keys, read_back or neither")
        offers = Offers(t.get("offers", "neither"))
        if offers is Offers.KEYS and not t.get("key_argument"):
            raise ValueError(f"{name}: offers = keys needs key_argument")
        if offers is Offers.READ_BACK and not t.get("read_back"):
            raise ValueError(f"{name}: offers = read_back needs a [read_back] table")
        error_means = t.get("error_means", "ambiguous")
        if error_means not in ("not_executed", "ambiguous"):
            raise ValueError(f"{name}: error_means must be not_executed or ambiguous")
        read_back = t.get("read_back")
        if read_back and not read_back.get("tool"):
            raise ValueError(f"{name}: [read_back] needs tool")
        rejected = _texts(name, t, "rejected_text")
        for side in ("found_text", "not_found_text"):
            _texts(name, read_back or {}, side)
        proto = ToolConfig(
            offers,
            lease_seconds=float(t.get("lease_seconds", 30)),
            in_flight_bound=float(t.get("in_flight_bound", 10)),
            resend_budget=int(t.get("resend_budget", 3)),
            poll_seconds=float(t.get("poll_seconds", 1)),
        )
        tools[name] = ProtectedTool(
            name,
            proto,
            list(t.get("business_key", [])),
            t.get("scope", "tenant"),
            t.get("key_argument"),
            error_means,
            bool(t.get("irreversible", False)),
            read_back,
            rejected,
        )
    return ProxyConfig(mode, data.get("store", ":memory:"), data.get("log"),
                       data.get("tenant", "default"), tools, keep)  # fmt: skip


def load(path: Path) -> ProxyConfig:
    cfg = parse(tomllib.loads(path.read_text(encoding="utf-8")))
    return replace(cfg, path=str(path))
