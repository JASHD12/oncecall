"""Scripted clients that call a write tool and react to failures.

Neither uses a language model. They stand for the two behaviours that matter:

- :class:`BlindRetrier` sends the call again after any error, with nothing that
  tells the service it is the same call. Many retry layers behave like this.
- :class:`CarefulClient` follows the rules payment systems use: one key per
  intended effect, created before the first attempt and kept through every
  retry; after an ambiguous failure, re-send with the same key if the service
  honours keys, otherwise wait out the in-flight bound and read back; if neither
  is possible, report ``unknown`` and stop. It never guesses.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from oncecall.faults.injector import AmbiguousError, Transport
from oncecall.world.services import ServiceError, ValidationError


class Status(StrEnum):
    """What the client tells its caller."""

    DONE = "done"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Outcome:
    status: Status
    attempts: int
    note: str = ""


@dataclass(frozen=True)
class ToolConfig:
    """What the caller knows about a write tool (in the real proxy: a config file)."""

    tool: str
    reference_field: str
    honours_keys: bool
    has_lookup: bool
    in_flight_bound: int = 5


def intent_key(scope: str, tool: str, arguments: dict[str, Any]) -> str:
    """One key per intended effect: hash of scope, tool and canonical arguments."""
    payload = json.dumps([scope, tool, arguments], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


@dataclass
class BlindRetrier:
    """Retries any error with a fresh, keyless request."""

    max_attempts: int = 3

    def run(self, transport: Transport, tool: str, arguments: dict[str, Any]) -> Outcome:
        for attempt in range(1, self.max_attempts + 1):
            try:
                transport.call(tool, arguments)
                return Outcome(Status.DONE, attempt)
            except ValidationError as exc:
                return Outcome(Status.FAILED, attempt, str(exc))
            except (AmbiguousError, ServiceError):
                continue
        return Outcome(Status.FAILED, self.max_attempts, "gave up")


@dataclass
class CarefulClient:
    """Keeps one key per intent and reconciles before it repeats anything."""

    config: ToolConfig
    scope: str = "task-1"
    max_attempts: int = 3

    def run(self, transport: Transport, tool: str, arguments: dict[str, Any]) -> Outcome:
        cfg = self.config
        key = intent_key(self.scope, tool, arguments) if cfg.honours_keys else None
        reference = str(arguments[cfg.reference_field])
        for attempt in range(1, self.max_attempts + 1):
            try:
                transport.call(tool, arguments, key)
                return Outcome(Status.DONE, attempt)
            except ValidationError as exc:
                return Outcome(Status.FAILED, attempt, str(exc))
            except (AmbiguousError, ServiceError) as exc:
                if cfg.honours_keys:
                    continue  # safe: same key, the service deduplicates
                if cfg.has_lookup:
                    transport.sleep(cfg.in_flight_bound)
                    if transport.lookup(tool, reference):
                        return Outcome(Status.DONE, attempt, "reconciled by read-back")
                    continue  # read-back shows nothing after the bound: re-send
                return Outcome(Status.UNKNOWN, attempt, f"held for a human: {exc}")
        return Outcome(Status.UNKNOWN, self.max_attempts, "attempts exhausted")
