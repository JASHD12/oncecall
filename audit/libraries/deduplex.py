"""deduplex 0.1.0 (MIT): `Guard(store=RedisStore(redis.Redis(...))).execute(key, fn)`.

README (PyPI, read 2026-12-16): Redis for multi-process use; the caller derives the key
(`derive_key(customer_id, amount, namespace=...)` in the README example); a concurrent
caller gets `DuplicateInProgressError`, or waits with `on_race="wait"`; records live
`default_ttl_seconds` (24 h). The expiry case sets the record's remaining TTL to 1 ms
in Redis instead of waiting a day. Redis at ONCECALL_LIB_REDIS (host:port).
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any, ClassVar

import redis
from deduplex import Guard, derive_key
from deduplex.store.redis_store import RedisStore

from oncecall.harness.tool import Tool

HOST, PORT = os.environ.get("ONCECALL_LIB_REDIS", "127.0.0.1:56379").split(":")


def _prefix(workdir: Path) -> str:
    return "h" + hashlib.sha1(str(workdir).encode()).hexdigest()[:10] + ":"


class Deduplex:
    name = "deduplex 0.1.0"
    settings: ClassVar[dict[str, str]] = {
        "default": "RedisStore, key from all arguments (README example), on_race='raise'",
        "business_wait": "RedisStore, key from invoice_id, on_race='wait'",
    }

    def tool_mode(self, setting: str) -> str:
        return "no_keys"

    def call(self, tool: Tool, workdir: Path, setting: str, key: str, args: dict[str, Any],
             store_down: bool) -> Any:  # fmt: skip
        port = 1 if store_down else int(PORT)
        client = redis.Redis(host=HOST, port=port, socket_connect_timeout=2)
        store = RedisStore(client, key_prefix=_prefix(workdir))
        if setting == "default":
            g = Guard(store=store)
            k = derive_key(args["invoice_id"], args["amount_cents"], namespace="pay")
        else:
            g = Guard(store=store, on_race="wait")
            k = derive_key(args["invoice_id"], namespace="pay")
        return g.execute(k, lambda: tool.pay(**args))

    def takeover_wait(self, setting: str) -> float:
        return 1.0  # no lease: an in-progress record lives for the TTL

    def expire(self, workdir: Path, setting: str) -> None:
        client = redis.Redis(host=HOST, port=int(PORT))
        for k in client.scan_iter(_prefix(workdir) + "*"):
            client.pexpire(k, 1)
        time.sleep(0.05)


ADAPTER = Deduplex()
