"""The reference protocol as a pure state machine (DESIGN.md).

``call`` is a generator. It yields actions (claim, read, compare-and-swap, send,
read back, sleep, log) and receives each action's reply, so the same code runs in the
deterministic simulator (``oncecall.sim``), which can stop it at any step, and
against a real store (``oncecall.core.runner``). It does no I/O itself.

``Flags`` switch on the five deliberately broken variants of B7. They exist to test
the tests: the simulator must catch each one.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Generator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from oncecall.core.keys import downstream_key


class State(StrEnum):
    CLAIMED = "claimed"
    SENT = "sent"
    DONE = "done"
    FAILED = "failed"  # certainly not executed; the key may be used again
    UNKNOWN = "unknown"  # held for a human


class Offers(StrEnum):
    """What the downstream service offers after an ambiguous failure."""

    KEYS = "keys"
    READ_BACK = "read_back"
    NEITHER = "neither"


@dataclass(frozen=True)
class Record:
    key: str
    request_hash: str
    state: State
    attempt: int
    lease_until: float
    downstream_key: str | None = None
    response: Any = None
    sent_at: float | None = None
    #: For a person: what a held call was and why it is held. The protocol never reads it
    #: to decide.
    note: dict[str, Any] | None = None


@dataclass(frozen=True)
class ToolConfig:
    offers: Offers
    lease_seconds: float = 30.0
    #: Longest time a sent request can still land (read-back case).
    in_flight_bound: float = 10.0
    #: Re-sends with the same key before the record is held as unknown.
    resend_budget: int = 3
    #: New attempts after a read-back found nothing.
    read_back_attempts: int = 2
    poll_seconds: float = 1.0


@dataclass(frozen=True)
class Operation:
    key: str
    request_hash: str
    arguments: dict[str, Any]
    #: The caller waits for another worker's lease until this time, then gives up.
    deadline: float = 0.0
    #: Tool name and identifying values; stored only if the call ends as held.
    about: dict[str, Any] | None = None


@dataclass(frozen=True)
class Flags:
    """The seeded bugs of B7; all off in the reference."""

    no_write_ahead: bool = False  # send before the record says `sent`
    blind_retry_on_takeover: bool = False  # take over a `sent` record and just send again
    non_atomic_claim: bool = False  # read, then insert: two workers can both win
    fresh_key_after_timeout: bool = False  # re-send with a new downstream key
    fail_open: bool = False  # store down: send anyway


# Actions -------------------------------------------------------------------------


@dataclass(frozen=True)
class Now:
    pass


@dataclass(frozen=True)
class Claim:
    """Insert ``record`` if no record has this key. Reply: ``(won, current record)``."""

    record: Record


@dataclass(frozen=True)
class Insert:
    """Unconditional insert (only the broken non-atomic claim uses it). Reply: None."""

    record: Record


@dataclass(frozen=True)
class Get:
    key: str


@dataclass(frozen=True)
class Cas:
    """Replace the record if its ``attempt`` still equals ``expected``. Reply: bool."""

    key: str
    expected: int
    record: Record


@dataclass(frozen=True)
class Send:
    """Call the service. Reply: an ``Outcome``."""

    key: str
    downstream_key: str | None
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ReadBack:
    """Ask the service whether the effect happened. Reply: the response, None if the
    service shows that there is none, or ``Unclear``."""

    arguments: dict[str, Any]


@dataclass(frozen=True)
class Unclear:
    """The reply of a look-up that proves neither the effect nor its absence.
    ``failed``: the look-up itself failed, so it is worth asking again."""

    reason: str = ""
    failed: bool = False


@dataclass(frozen=True)
class Sleep:
    seconds: float


@dataclass(frozen=True)
class Log:
    entry: dict[str, Any]


Action = Now | Claim | Insert | Get | Cas | Send | ReadBack | Sleep | Log


class StoreDown(Exception):
    """Raised by a store (sent into the generator) when it cannot be reached."""


# Outcomes of a send ---------------------------------------------------------------


class Kind(StrEnum):
    SUCCESS = "success"
    NOT_EXECUTED = "not_executed"  # validation error, connection refused
    AMBIGUOUS = "ambiguous"  # time-out, reset, 5xx


@dataclass(frozen=True)
class Outcome:
    kind: Kind
    response: Any = None
    reason: str = ""
    #: An ambiguous outcome where the service did answer, with an error. It may still
    #: have acted first; if a look-up finds nothing, its error is the result.
    answered: bool = False


# Results to the caller -----------------------------------------------------------


class Status(StrEnum):
    SUCCESS = "success"
    REPLAYED = "replayed"
    FAILED = "failed"  # not executed
    CONFLICT = "conflict"  # same key, other arguments
    IN_PROGRESS = "in_progress"  # another worker holds it; try again later
    HELD = "held"  # unknown; needs a human
    LOST_LEASE = "lost_lease"  # this worker was taken over
    STORE_DOWN = "store_down"  # refused before anything was sent


@dataclass(frozen=True)
class Result:
    status: Status
    response: Any = None
    detail: str = ""


Proto = Generator[Action, Any, Result]


def _log(event: str, rec: Record, **extra: Any) -> Log:
    return Log(
        {"event": event, "key": rec.key, "attempt": rec.attempt, "state": rec.state.value, **extra}
    )


def call(cfg: ToolConfig, op: Operation, flags: Flags | None = None) -> Proto:
    """Run one call of an operation to a result."""
    flags = flags or Flags()
    try:
        now = yield Now()
        fresh = Record(op.key, op.request_hash, State.CLAIMED, 1, now + cfg.lease_seconds)
        if flags.non_atomic_claim:
            current = yield Get(op.key)
            if current is None:
                yield Insert(fresh)
                won, rec = True, fresh
            else:
                won, rec = False, current
        else:
            won, rec = yield Claim(fresh)
    except StoreDown:
        if flags.fail_open:
            outcome = yield Send(op.key, downstream_key(op.key), op.arguments)
            if outcome.kind is Kind.SUCCESS:
                return Result(Status.SUCCESS, outcome.response, "store down, sent anyway")
            return Result(Status.FAILED, detail="store down, sent anyway")
        return Result(Status.STORE_DOWN)
    try:
        if won:
            yield _log("claimed", rec)
            return (yield from _execute(cfg, op, rec, flags))
        return (yield from _loser(cfg, op, rec, flags))
    except StoreDown:
        return Result(Status.STORE_DOWN, detail="store unreachable during the call")


_CALL_STATE = {
    State.DONE: "done",
    State.UNKNOWN: "held",
    State.CLAIMED: "in progress",
    State.SENT: "in progress",
}


def _loser(cfg: ToolConfig, op: Operation, rec: Record, flags: Flags) -> Proto:
    while True:
        # A failed record had no effect, so the caller may correct the arguments.
        if rec.request_hash != op.request_hash and rec.state is not State.FAILED:
            detail = f"same key, different arguments; the first call is {_CALL_STATE[rec.state]}"
            return Result(Status.CONFLICT, detail=detail)
        if rec.state is State.DONE:
            return Result(Status.REPLAYED, rec.response)
        if rec.state is State.UNKNOWN:
            why = (rec.note or {}).get("reason")
            return Result(Status.HELD, detail=why or "outcome unknown; held for a human")
        now = yield Now()
        if rec.state is State.FAILED:
            taken = dataclasses.replace(
                rec,
                request_hash=op.request_hash,
                state=State.CLAIMED,
                attempt=rec.attempt + 1,
                lease_until=now + cfg.lease_seconds,
                sent_at=None,
            )
            if (yield Cas(op.key, rec.attempt, taken)):
                yield _log("retry_after_failed", taken)
                return (yield from _execute(cfg, op, taken, flags))
        elif rec.lease_until > now:
            if now >= op.deadline:
                return Result(Status.IN_PROGRESS)
            yield Sleep(min(cfg.poll_seconds, max(op.deadline - now, 0.0)))
        else:
            taken = dataclasses.replace(
                rec, attempt=rec.attempt + 1, lease_until=now + cfg.lease_seconds
            )
            if (yield Cas(op.key, rec.attempt, taken)):
                yield _log("take_over", taken)
                if taken.state is State.SENT and not flags.blind_retry_on_takeover:
                    return (yield from _reconcile(cfg, op, taken, flags, None))
                return (yield from _execute(cfg, op, taken, flags))
        current = yield Get(op.key)
        if current is None:  # cannot happen with a correct store; refuse rather than guess
            return Result(Status.HELD, detail="record vanished")
        rec = current


def _execute(cfg: ToolConfig, op: Operation, rec: Record, flags: Flags) -> Proto:
    dk = rec.downstream_key or (downstream_key(op.key) if cfg.offers is Offers.KEYS else None)
    if flags.no_write_ahead:
        outcome = yield Send(op.key, dk, op.arguments)
        now = yield Now()
        sent = dataclasses.replace(rec, state=State.SENT, downstream_key=dk, sent_at=now)
        if not (yield Cas(op.key, rec.attempt, sent)):
            return Result(Status.LOST_LEASE)
    else:
        now = yield Now()
        sent = dataclasses.replace(rec, state=State.SENT, downstream_key=dk, sent_at=now)
        if not (yield Cas(op.key, rec.attempt, sent)):
            return Result(Status.LOST_LEASE)
        yield _log("sent", sent)
        outcome = yield Send(op.key, dk, op.arguments)
    return (yield from _settle(cfg, op, sent, outcome, flags))


def _settle(cfg: ToolConfig, op: Operation, rec: Record, outcome: Outcome, flags: Flags) -> Proto:
    if outcome.kind is Kind.SUCCESS:
        return (yield from _finish(op, rec, State.DONE, outcome.response))
    if outcome.kind is Kind.NOT_EXECUTED:
        return (yield from _finish(op, rec, State.FAILED, outcome.response, outcome.reason))
    yield _log("ambiguous", rec, reason=outcome.reason)
    return (yield from _reconcile(cfg, op, rec, flags, outcome))


def _finish(op: Operation, rec: Record, state: State, response: Any, reason: str = "") -> Proto:
    final = dataclasses.replace(rec, state=state, response=response)
    if not (yield Cas(op.key, rec.attempt, final)):
        return Result(Status.LOST_LEASE)
    yield _log(state.value, final, reason=reason)
    if state is State.DONE:
        return Result(Status.SUCCESS, response)
    if state is State.FAILED:
        return Result(Status.FAILED, response, detail=reason)
    return Result(Status.HELD, detail=reason)


def _look(cfg: ToolConfig, op: Operation) -> Generator[Action, Any, Any]:
    """Ask the service; a look-up that fails is asked again, an unclear answer is not."""
    found: Any = Unclear("no look-up was made")
    for i in range(max(cfg.read_back_attempts, 1)):
        if i:
            yield Sleep(cfg.poll_seconds * (2 ** (i - 1)))
        found = yield ReadBack(op.arguments)
        if not (isinstance(found, Unclear) and found.failed):
            break
    return found


def _reconcile(
    cfg: ToolConfig, op: Operation, rec: Record, flags: Flags, last: Outcome | None
) -> Proto:
    """Settle a sent call whose outcome is unknown. ``last`` is that outcome, or None
    after a take-over."""
    if cfg.offers is Offers.KEYS:
        for i in range(cfg.resend_budget):
            dk = rec.downstream_key
            if flags.fresh_key_after_timeout:
                dk = downstream_key(f"{op.key}/{rec.attempt}/{i}")
            last = yield Send(op.key, dk, op.arguments)
            if last.kind is Kind.SUCCESS:
                return (yield from _finish(op, rec, State.DONE, last.response))
            if last.kind is Kind.NOT_EXECUTED:
                return (yield from _finish(op, rec, State.FAILED, last.response, last.reason))
            yield Sleep(cfg.poll_seconds * (2**i))
        return (yield from _hold(op, rec, "re-send budget spent", last))
    if cfg.offers is Offers.READ_BACK:
        for sends_left in range(cfg.read_back_attempts, -1, -1):
            now = yield Now()
            sent_at = rec.sent_at if rec.sent_at is not None else now
            wait = sent_at + cfg.in_flight_bound - now
            if wait > 0:
                yield Sleep(wait)
            found = yield from _look(cfg, op)
            if isinstance(found, Unclear):
                return (yield from _hold(op, rec, f"look-up unclear: {found.reason}", last))
            if found is not None:
                return (yield from _finish(op, rec, State.DONE, found))
            # Not found within the bound: certainly not executed.
            if last is not None and last.answered:
                return (yield from _finish(op, rec, State.FAILED, last.response, last.reason))
            if not sends_left:
                break
            now = yield Now()
            again = dataclasses.replace(
                rec, attempt=rec.attempt + 1, sent_at=now, lease_until=now + cfg.lease_seconds
            )
            if not (yield Cas(op.key, rec.attempt, again)):
                return Result(Status.LOST_LEASE)
            yield _log("resend_after_read_back", again)
            rec = again
            last = yield Send(op.key, None, op.arguments)
            if last.kind is Kind.SUCCESS:
                return (yield from _finish(op, rec, State.DONE, last.response))
            if last.kind is Kind.NOT_EXECUTED:
                return (yield from _finish(op, rec, State.FAILED, last.response, last.reason))
        return (yield from _hold(op, rec, "read-back attempts spent", last))
    return (yield from _hold(op, rec, "no key, no read-back", last))


def _hold(op: Operation, rec: Record, why: str, last: Outcome | None) -> Proto:
    """Leave the record for a person, with the last error as the reason."""
    if last is not None and last.reason:
        why = f"{why}; last error: {last.reason}"
    noted = dataclasses.replace(rec, note={**(op.about or {}), "reason": why})
    return (yield from _finish(op, noted, State.UNKNOWN, None, why))


__all__ = [
    "Action",
    "Cas",
    "Claim",
    "Flags",
    "Get",
    "Insert",
    "Kind",
    "Log",
    "Now",
    "Offers",
    "Operation",
    "Outcome",
    "ReadBack",
    "Record",
    "Result",
    "Send",
    "Sleep",
    "State",
    "Status",
    "StoreDown",
    "ToolConfig",
    "Unclear",
    "call",
]
