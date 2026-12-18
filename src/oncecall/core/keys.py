"""Operation identity: canonical arguments, request hash and the operation key (DESIGN.md)."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical(arguments: dict[str, Any]) -> str:
    """JSON with sorted keys and no insignificant whitespace."""
    return json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _h(*parts: str) -> str:
    digest = hashlib.sha256()
    for p in parts:
        digest.update(p.encode("utf-8"))
        digest.update(b"\x00")  # so ("ab", "c") and ("a", "bc") differ
    return digest.hexdigest()


def request_hash(tool: str, arguments: dict[str, Any]) -> str:
    """Hash of tool and canonical arguments: same key, other hash means a conflict."""
    return _h("request", tool, canonical(arguments))


def operation_key(
    tool: str,
    arguments: dict[str, Any],
    *,
    task: str,
    effect: str | None = None,
    business_key: list[str] | None = None,
    scope: str = "task",
    tenant: str = "",
) -> str:
    """The key of one intended operation.

    With ``business_key`` fields: ``H(scope, effect, business fields)``, so a rephrased
    call for the same invoice is the same operation. Without: ``H(task, tool,
    canonical arguments)``, so any change in the arguments is a new operation.
    """
    if business_key:
        missing = [f for f in business_key if f not in arguments]
        if missing:
            raise ValueError(f"business key fields missing from the arguments: {missing}")
        fields = canonical({f: arguments[f] for f in business_key})
        where = task if scope == "task" else f"tenant:{tenant}"
        return _h("business", where, effect or tool, fields)
    return _h("arguments", task, tool, canonical(arguments))


def downstream_key(key: str) -> str:
    """The idempotency key sent to a service: fixed per operation, never per attempt."""
    return "oc-" + _h("downstream", key)[:32]
