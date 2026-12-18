"""Simulated services with side effects, and the ground truth they write.

Every effect a service performs is appended to a :class:`GroundTruth` record that
callers never see. Tests and the checker count effects there, not in what the
caller was told.

A service runs in one of four modes (``ServiceMode``), which decide what it offers
a careful caller:

- ``no_keys``: no idempotency key and no way to read back. A repeated call repeats
  the effect.
- ``lookup_only``: no key, but a read tool shows which effects happened for a
  business reference.
- ``keys``: honours an idempotency key: the same key returns the first result and
  performs nothing again. Read-back is available too.
- ``keys_fresh_after_5xx``: honours keys, but forgets a key when the attempt
  ended in a server error, so a retry with the same key runs again. This models a
  weakness discussed for one agentic checkout protocol (ACP issue #325).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ServiceMode(StrEnum):
    """What a service offers a caller who wants to retry safely."""

    NO_KEYS = "no_keys"
    LOOKUP_ONLY = "lookup_only"
    KEYS = "keys"
    KEYS_FRESH_AFTER_5XX = "keys_fresh_after_5xx"

    @property
    def honours_keys(self) -> bool:
        return self in (ServiceMode.KEYS, ServiceMode.KEYS_FRESH_AFTER_5XX)

    @property
    def has_lookup(self) -> bool:
        return self is not ServiceMode.NO_KEYS


@dataclass(frozen=True)
class Effect:
    """One side effect that really happened."""

    seq: int
    service: str
    tool: str
    reference: str
    arguments: dict[str, Any]
    step: int


@dataclass
class GroundTruth:
    """Append-only record of effects. Callers must not read it."""

    effects: list[Effect] = field(default_factory=list)

    def append(
        self, service: str, tool: str, reference: str, arguments: dict[str, Any], step: int
    ) -> Effect:
        effect = Effect(len(self.effects), service, tool, reference, dict(arguments), step)
        self.effects.append(effect)
        return effect

    def count(self, service: str, tool: str, reference: str) -> int:
        """Number of effects for one business reference of one tool."""
        return sum(
            1
            for e in self.effects
            if e.service == service and e.tool == tool and e.reference == reference
        )


class ServiceError(Exception):
    """A server error (5xx). The effect may or may not have happened."""


class ValidationError(Exception):
    """The request was rejected before anything was executed."""


class KeyConflictError(Exception):
    """The same idempotency key was sent with different arguments."""


def request_hash(tool: str, arguments: dict[str, Any]) -> str:
    """Stable hash of a tool name and its arguments (sorted keys, compact JSON)."""
    payload = json.dumps([tool, arguments], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class ToolSpec:
    """A write tool of a service and the argument that names its business object."""

    name: str
    reference_field: str
    required: tuple[str, ...]


@dataclass
class _KeyRecord:
    request_hash: str
    response: dict[str, Any]


class Service:
    """A simulated service with write tools, an optional read tool and a mode."""

    name: str = "service"
    tools: tuple[ToolSpec, ...] = ()

    def __init__(self, truth: GroundTruth, mode: ServiceMode) -> None:
        self.truth = truth
        self.mode = mode
        self._keys: dict[str, _KeyRecord] = {}

    @classmethod
    def tool_spec(cls, name: str) -> ToolSpec:
        """The spec of a write tool; ``ValidationError`` if the service has none."""
        for spec in cls.tools:
            if spec.name == name:
                return spec
        raise ValidationError(f"unknown tool {name!r} on {cls.name}")

    def tool(self, name: str) -> ToolSpec:
        return self.tool_spec(name)

    def commit(
        self,
        tool: str,
        arguments: dict[str, Any],
        step: int,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Execute a write tool: validate, honour a key if the mode allows, record the effect."""
        spec = self.tool(tool)
        missing = [f for f in spec.required if f not in arguments]
        if missing:
            raise ValidationError(f"{tool}: missing {', '.join(missing)}")
        rhash = request_hash(tool, arguments)
        if idempotency_key is not None and self.mode.honours_keys:
            seen = self._keys.get(idempotency_key)
            if seen is not None:
                if seen.request_hash != rhash:
                    raise KeyConflictError(idempotency_key)
                return {**seen.response, "replayed": True}
        reference = str(arguments[spec.reference_field])
        effect = self.truth.append(self.name, tool, reference, arguments, step)
        response = {"ok": True, "id": f"{self.name}-{effect.seq}", "reference": reference}
        if idempotency_key is not None and self.mode.honours_keys:
            self._keys[idempotency_key] = _KeyRecord(rhash, response)
        return dict(response)

    def forget_key_after_5xx(self, idempotency_key: str | None) -> None:
        """Called by the transport when an attempt ended in a server error."""
        if idempotency_key is not None and self.mode is ServiceMode.KEYS_FRESH_AFTER_5XX:
            self._keys.pop(idempotency_key, None)

    def lookup(self, tool: str, reference: str) -> list[str]:
        """Read back the ids of effects for a business reference, if the mode allows it."""
        if not self.mode.has_lookup:
            raise ValidationError(f"{self.name} offers no read-back")
        self.tool(tool)
        return [
            f"{self.name}-{e.seq}"
            for e in self.truth.effects
            if e.service == self.name and e.tool == tool and e.reference == reference
        ]


class Payments(Service):
    """Pays invoices. One invoice should be paid once."""

    name = "payments"
    tools = (ToolSpec("pay_invoice", "invoice_id", ("invoice_id", "amount_cents", "currency")),)


class Orders(Service):
    """Places fund orders. Instalments of a recurring plan repeat on purpose."""

    name = "orders"
    tools = (
        ToolSpec("redeem", "order_ref", ("order_ref", "fund", "units")),
        ToolSpec("switch", "order_ref", ("order_ref", "from_fund", "to_fund", "units")),
        ToolSpec("instalment", "instalment_ref", ("instalment_ref", "plan", "amount_cents")),
    )


class Notify(Service):
    """Sends e-mail. One message per message reference."""

    name = "notify"
    tools = (ToolSpec("send_email", "message_ref", ("message_ref", "to", "subject")),)


SERVICES: dict[str, type[Service]] = {s.name: s for s in (Payments, Orders, Notify)}
