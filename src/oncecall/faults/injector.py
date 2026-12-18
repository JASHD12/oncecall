"""Fault plans and a deterministic transport that applies them.

The transport sits between a caller and a simulated service. Time is a step
counter, not the wall clock, so a run is fully decided by its seed and its plan.

A fault applies to the first attempt of a call. Later attempts go through
normally, which is the case that matters: the retry is what repeats the effect.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from oncecall.world.services import Service, ServiceError


class Fault(StrEnum):
    """What goes wrong on the first attempt of a call."""

    NONE = "none"
    LOST_RESPONSE = "lost_response"
    TIMEOUT_AFTER_COMMIT = "timeout_after_commit"
    TIMEOUT_BEFORE_COMMIT = "timeout_before_commit"
    LATE_COMMIT = "late_commit"
    ERROR_AFTER_COMMIT = "error_after_commit"
    ERROR_THEN_SUCCESS = "error_then_success"
    DUPLICATE_DELIVERY = "duplicate_delivery"


class AmbiguousError(Exception):
    """The caller cannot tell whether the effect happened (timeout, lost stream)."""


@dataclass
class _Pending:
    due_step: int
    tool: str
    arguments: dict[str, Any]
    key: str | None


@dataclass
class Transport:
    """Delivers calls to one service and injects one fault on the first attempt.

    ``max_late_steps`` bounds how long a late commit can stay in flight. The actual
    delay is drawn from the seeded generator, so it differs between seeds but not
    between two runs with the same seed.
    """

    service: Service
    fault: Fault
    seed: int
    max_late_steps: int = 5
    step: int = 0
    attempts: int = 0
    _rng: random.Random = field(init=False, repr=False)
    _pending: list[_Pending] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def sleep(self, steps: int) -> None:
        """Advance time; deliver late commits that fall due."""
        for _ in range(max(steps, 0)):
            self.step += 1
            self._deliver_due()

    def _deliver_due(self) -> None:
        due = [p for p in self._pending if p.due_step <= self.step]
        self._pending = [p for p in self._pending if p.due_step > self.step]
        for p in due:
            self.service.commit(p.tool, p.arguments, self.step, p.key)

    def call(
        self, tool: str, arguments: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        """Send one attempt. Raises ``AmbiguousError`` or ``ServiceError`` on a fault."""
        self.attempts += 1
        self.sleep(1)
        first = self.attempts == 1
        fault = self.fault if first else Fault.NONE
        svc = self.service

        if fault is Fault.NONE:
            return svc.commit(tool, arguments, self.step, idempotency_key)
        if fault in (Fault.LOST_RESPONSE, Fault.TIMEOUT_AFTER_COMMIT):
            svc.commit(tool, arguments, self.step, idempotency_key)
            raise AmbiguousError(fault.value)
        if fault is Fault.TIMEOUT_BEFORE_COMMIT:
            raise AmbiguousError(fault.value)
        if fault is Fault.LATE_COMMIT:
            delay = self._rng.randint(1, self.max_late_steps)
            pending = _Pending(self.step + delay, tool, dict(arguments), idempotency_key)
            self._pending.append(pending)
            raise AmbiguousError(fault.value)
        if fault is Fault.ERROR_AFTER_COMMIT:
            svc.commit(tool, arguments, self.step, idempotency_key)
            svc.forget_key_after_5xx(idempotency_key)
            raise ServiceError(fault.value)
        if fault is Fault.ERROR_THEN_SUCCESS:
            svc.forget_key_after_5xx(idempotency_key)
            raise ServiceError(fault.value)
        if fault is Fault.DUPLICATE_DELIVERY:
            svc.commit(tool, arguments, self.step, idempotency_key)
            return svc.commit(tool, arguments, self.step, idempotency_key)
        raise AssertionError(f"unhandled fault {fault}")  # pragma: no cover

    def lookup(self, tool: str, reference: str) -> list[str]:
        """Read back through the same transport (reads are not faulted)."""
        self.sleep(1)
        return self.service.lookup(tool, reference)

    def settle(self) -> None:
        """Deliver every late commit still in flight (used before counting effects)."""
        while self._pending:
            self.sleep(1)
