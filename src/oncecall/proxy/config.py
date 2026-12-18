"""Proxy configuration (TOML).

```toml
mode = "enforce"            # or "observe": decide and log, but always forward
store = "oncecall.db"       # SQLite file; "postgresql://..." for Postgres
log = "decisions.jsonl"     # hash-chained decision log (optional)
tenant = "default"          # scope of keys when a tool's scope is "tenant"

[tool.pay_invoice]
offers = "keys"             # keys | read_back | neither
business_key = ["invoice_id"]
key_argument = "idempotency_key"   # the argument that carries the downstream key
error_means = "not_executed"       # an error result: not_executed | ambiguous
irreversible = false        # true: the first call waits for `oncecall approve`
lease_seconds = 30
in_flight_bound = 10

[tool.pay_invoice.read_back]       # with offers = "read_back"
tool = "lookup"
arguments = { tool = "pay_invoice", reference = "{invoice_id}" }
```

Tools that are not listed pass through untouched.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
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
    error_means: str = "not_executed"
    irreversible: bool = False
    read_back: dict[str, Any] | None = None


@dataclass(frozen=True)
class ProxyConfig:
    mode: str = "enforce"
    store: str = ":memory:"
    log: str | None = None
    tenant: str = "default"
    tools: dict[str, ProtectedTool] = field(default_factory=dict)


def parse(data: dict[str, Any]) -> ProxyConfig:
    mode = data.get("mode", "enforce")
    if mode not in ("enforce", "observe"):
        raise ValueError(f"mode must be enforce or observe, not {mode!r}")
    tools = {}
    for name, t in data.get("tool", {}).items():
        offers = Offers(t.get("offers", "neither"))
        if offers is Offers.KEYS and not t.get("key_argument"):
            raise ValueError(f"{name}: offers = keys needs key_argument")
        if offers is Offers.READ_BACK and not t.get("read_back"):
            raise ValueError(f"{name}: offers = read_back needs a [read_back] table")
        error_means = t.get("error_means", "not_executed")
        if error_means not in ("not_executed", "ambiguous"):
            raise ValueError(f"{name}: error_means must be not_executed or ambiguous")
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
            t.get("read_back"),
        )
    return ProxyConfig(mode, data.get("store", ":memory:"), data.get("log"),
                       data.get("tenant", "default"), tools)  # fmt: skip


def load(path: Path) -> ProxyConfig:
    return parse(tomllib.loads(path.read_text(encoding="utf-8")))
