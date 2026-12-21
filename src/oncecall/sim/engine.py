"""A discrete-event simulator for the protocol (B7).

One seed (or one Hypothesis draw) gives one schedule: for every send, whether it
succeeds, is refused, loses its response, times out before or after the effect, or
commits late; whether a request is delivered twice; where workers pause or crash;
when the store is down. Clients call again after a failure, the way an agent would.
At the end a completer resolves what is left, and the invariants are checked:

1. at most one effect per operation (keys and neither always; read-back while the
   in-flight time and pauses stay under the bound);
2. a success returned to a caller means exactly one effect;
3. no effect without a ``sent`` record before it;
4. every replay equals the first response;
5. different operations are never merged;
6. no record is left ``claimed`` or ``sent``;
7. the decision log's hash chain verifies;
8. no record becomes ``failed`` after its effect (read-back within its bound, neither).
"""

from __future__ import annotations

import functools
import heapq
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from oncecall.core.keys import operation_key, request_hash
from oncecall.core.log import DecisionLog, verify
from oncecall.core.protocol import (
    Cas,
    Claim,
    Flags,
    Get,
    Insert,
    Kind,
    Log,
    Now,
    Offers,
    Operation,
    Outcome,
    ReadBack,
    Result,
    Send,
    Sleep,
    State,
    Status,
    StoreDown,
    ToolConfig,
    Unclear,
    call,
)
from oncecall.core.store import MemoryStore

FATES = (
    "ok",
    "ok",
    "ok",
    "refused",
    "lost_response",
    "timeout_before_commit",
    "late_commit",
    "error_after_commit",
)
RETRY_ON = {Status.IN_PROGRESS, Status.LOST_LEASE, Status.STORE_DOWN, Status.FAILED}


class Chooser(Protocol):
    def choose(self, label: str, n: int) -> int:
        """An index in ``range(n)``."""
        ...


class RandomChooser:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)

    def choose(self, label: str, n: int) -> int:
        return self.rng.randrange(n)


@dataclass(frozen=True)
class SimConfig:
    offers: Offers
    operations: int = 3
    #: Concurrent callers per operation (an agent that sends the same call twice).
    callers: int = 2
    client_attempts: int = 4
    #: 1 in N chance per step of a worker crash, a pause, or the store being down.
    crash_one_in: int = 12
    pause_one_in: int = 8
    store_down_one_in: int = 0
    duplicate_one_in: int = 6
    #: 1 in N chance that an ambiguous send is an error the service answered with (it
    #: may have acted all the same), and that a look-up is unclear or fails.
    answered_one_in: int = 3
    unclear_one_in: int = 8
    #: Keep late commits and pauses under the bound (the guaranteed case).
    respect_bounds: bool = True
    #: Longest late commit, as a fraction of the in-flight bound, when bounds are kept.
    #: Pauses before the send add to it, so 0.9 is too much (docs/BUGS_FOUND.md).
    late_commit_max: float = 0.5
    #: After everything settled: purge finished records, then the agent calls again
    #: (``key_expired``). Safe only where the service still knows the key.
    retry_after_expiry: bool = False
    #: Longest pause when bounds are not respected.
    long_pause: float = 120.0
    tool: ToolConfig = field(default_factory=lambda: ToolConfig(Offers.KEYS))
    flags: Flags = field(default_factory=Flags)


@dataclass
class Effect:
    op: int
    seq: int
    downstream_key: str | None
    response: dict[str, Any]


@dataclass
class SimReport:
    violations: list[str]
    effects: list[Effect]
    results: list[tuple[int, Result]]
    steps: int
    log: list[dict[str, Any]]

    @property
    def ok(self) -> bool:
        return not self.violations


@dataclass
class _Worker:
    wid: int
    op: int
    caller: int
    attempt: int
    gen: Any
    alive: bool = True


class _Sim:
    def __init__(self, cfg: SimConfig, chooser: Chooser) -> None:
        self.cfg, self.ch = cfg, chooser
        self.tool = ToolConfig(**{**cfg.tool.__dict__, "offers": cfg.offers})
        self.t = 0.0
        self.seq = 0
        self.queue: list[tuple[float, int, Callable[[], None]]] = []
        self.store = MemoryStore()
        self.log = DecisionLog()
        self.effects: list[Effect] = []
        self.keys: dict[str, dict[str, Any]] = {}
        self.results: list[tuple[int, Result]] = []
        self.violations: list[str] = []
        self.steps = 0
        self.next_wid = 0
        self.ops = [self._operation(i) for i in range(cfg.operations)]

    # set-up ---------------------------------------------------------------------

    def _operation(self, i: int) -> Operation:
        args = {"invoice_id": f"inv-{i}", "amount_cents": 100 + i, "currency": "EUR"}
        key = operation_key(
            "pay_invoice", args, task="sim", effect="payment", business_key=["invoice_id"]
        )
        return Operation(key, request_hash("pay_invoice", args), args)

    def at(self, when: float, fn: Callable[[], None]) -> None:
        self.seq += 1
        heapq.heappush(self.queue, (when, self.seq, fn))

    def pick(self, label: str, n: int, one_in: int) -> bool:
        return one_in > 0 and self.ch.choose(label, one_in) == 0 and n > 0

    # the service ------------------------------------------------------------------

    def _commit(self, op: int, dk: str | None) -> dict[str, Any]:
        if dk is not None and self.cfg.offers is Offers.KEYS and dk in self.keys:
            return self.keys[dk]
        response = {"id": f"eff-{len(self.effects)}", "reference": f"inv-{op}"}
        self.effects.append(Effect(op, len(self.effects), dk, response))
        if dk is not None and self.cfg.offers is Offers.KEYS:
            self.keys[dk] = response
        return response

    def _send(self, w: _Worker, action: Send) -> None:
        rec = self.store.records.get(action.key)
        if rec is None or rec.state is not State.SENT:
            self.violations.append(
                f"I3 send without a sent record: op {w.op}, record "
                f"{rec.state.value if rec else 'missing'} at t={self.t:.1f}"
            )
        fate = FATES[self.ch.choose("fate", len(FATES))]
        latency = 0.5 * (1 + self.ch.choose("latency", 4))
        dup = self.cfg.offers is Offers.KEYS and self.pick("dup", 1, self.cfg.duplicate_one_in)
        reply: Outcome
        if fate == "ok":
            reply = Outcome(Kind.SUCCESS, self._commit(w.op, action.downstream_key))
        elif fate == "refused":
            reply = Outcome(Kind.NOT_EXECUTED, reason="refused")
        elif fate in ("lost_response", "error_after_commit"):
            self._commit(w.op, action.downstream_key)
            reply = Outcome(Kind.AMBIGUOUS, reason=fate)
        elif fate == "timeout_before_commit":
            reply = Outcome(Kind.AMBIGUOUS, reason=fate)
        else:  # late_commit: the caller times out; the effect lands later
            bound = self.tool.in_flight_bound
            # Under the bound, a late commit plus pauses before the send stay below it.
            steps = round(self.cfg.late_commit_max * 10) if self.cfg.respect_bounds else 30
            delay = bound * (1 + self.ch.choose("late", steps)) / 10
            op, dk = w.op, action.downstream_key
            self.at(self.t + delay, lambda: self._commit_late(op, dk))
            reply = Outcome(Kind.AMBIGUOUS, reason=fate)
        if reply.kind is Kind.AMBIGUOUS and self.pick("answered", 1, self.cfg.answered_one_in):
            reply = Outcome(Kind.AMBIGUOUS, reason=f"error answer, {fate}", answered=True)
        if dup:
            op, dk = w.op, action.downstream_key
            self.at(self.t + latency / 2, lambda: self._commit_late(op, dk))
        self.at(self.t + latency, lambda: self._step(w, reply))

    def _commit_late(self, op: int, dk: str | None) -> None:
        self._commit(op, dk)

    def _read_back(self, w: _Worker) -> Any:
        if self.cfg.offers is not Offers.READ_BACK:
            raise RuntimeError("read-back used without the service offering it")
        if self.pick("unclear", 1, self.cfg.unclear_one_in):
            return Unclear("simulated", failed=self.ch.choose("look_failed", 2) == 0)
        found = [e.response for e in self.effects if e.op == w.op]
        return found[0] if found else None

    # workers ----------------------------------------------------------------------

    def start(self, op: int, caller: int, attempt: int) -> None:
        self.next_wid += 1
        o = self.ops[op]
        o = Operation(o.key, o.request_hash, o.arguments, deadline=self.t + 5.0)
        w = _Worker(self.next_wid, op, caller, attempt, call(self.tool, o, self.cfg.flags))
        self._step(w, None)

    def _client_after(self, w: _Worker, result: Result | None) -> None:
        if result is not None:
            self.results.append((w.op, result))
        if (
            result is None or result.status in RETRY_ON
        ) and w.attempt + 1 < self.cfg.client_attempts:
            backoff = 2.0 * (1 + self.ch.choose("backoff", 8))
            self.at(self.t + backoff, lambda: self.start(w.op, w.caller, w.attempt + 1))

    def _step(self, w: _Worker, reply: Any, error: BaseException | None = None) -> None:
        if not w.alive:
            return
        self.steps += 1
        if self.steps > 200_000:
            raise RuntimeError("simulation did not settle")
        if self.pick("crash", 1, self.cfg.crash_one_in):
            w.alive = False
            w.gen.close()
            self._client_after(w, None)
            return
        if self.pick("pause", 1, self.cfg.pause_one_in):
            long = (not self.cfg.respect_bounds) and self.ch.choose("long", 2) == 0
            pause = self.cfg.long_pause if long else 0.5 * (1 + self.ch.choose("pause", 4))
            self.at(self.t + pause, lambda: self._resume(w, reply, error))
            return
        self._resume(w, reply, error)

    def _resume(self, w: _Worker, reply: Any, error: BaseException | None) -> None:
        try:
            action = w.gen.throw(error) if error is not None else w.gen.send(reply)
        except StopIteration as stop:
            w.alive = False
            self._client_after(w, stop.value)
            return
        self._act(w, action)

    def _act(self, w: _Worker, action: Any) -> None:
        if isinstance(action, Claim | Insert | Get | Cas) and self.pick(
            "store_down", 1, self.cfg.store_down_one_in
        ):
            self.at(self.t + 0.1, lambda: self._step(w, None, StoreDown("down")))
            return
        if isinstance(action, Now):
            self._step(w, self.t)
        elif isinstance(action, Claim):
            self._step(w, self.store.claim(action.record))
        elif isinstance(action, Insert):
            self.store.insert(action.record)
            self._step(w, None)
        elif isinstance(action, Get):
            self._step(w, self.store.get(action.key))
        elif isinstance(action, Cas):
            swapped = self.store.cas(action.key, action.expected, action.record)
            if swapped and action.record.state is State.FAILED:
                self._check_failed(w.op)
            self._step(w, swapped)
        elif isinstance(action, Send):
            self._send(w, action)
        elif isinstance(action, ReadBack):
            self._step(w, self._read_back(w))
        elif isinstance(action, Sleep):
            self.at(self.t + action.seconds, lambda: self._step(w, None))
        elif isinstance(action, Log):
            self.log.append({**action.entry, "t": self.t})
            self._step(w, None)
        else:
            raise TypeError(f"unknown action {action!r}")

    # run ----------------------------------------------------------------------------

    def drain(self) -> None:
        while self.queue:
            when, _, fn = heapq.heappop(self.queue)
            self.t = max(self.t, when)
            fn()

    def run(self) -> SimReport:
        for op in range(self.cfg.operations):
            for caller in range(self.cfg.callers):
                start = 0.5 * self.ch.choose("start", 6)
                self.at(start, functools.partial(self.start, op, caller, 0))
        self.drain()
        # Completer: after every lease and bound has passed, one fault-free call per
        # operation resolves what crashed workers left behind.
        self.t += self.tool.lease_seconds + self.tool.in_flight_bound * 4 + 1
        faulty = self.cfg
        self.cfg = SimConfig(
            **{
                **faulty.__dict__,
                "crash_one_in": 0,
                "pause_one_in": 0,
                "store_down_one_in": 0,
                "duplicate_one_in": 0,
                "answered_one_in": 0,
                "unclear_one_in": 0,
                "client_attempts": 1,
            }
        )
        self.ch = _FaultFree(self.ch)
        for op in range(faulty.operations):
            self.at(self.t, functools.partial(self.start, op, -1, 0))
        self.drain()
        if faulty.retry_after_expiry:
            self.t += 1.0
            self.store.purge(before=self.t)
            for op in range(faulty.operations):
                self.at(self.t, functools.partial(self.start, op, -2, 0))
            self.drain()
        self.cfg = faulty
        self._check()
        return SimReport(self.violations, self.effects, self.results, self.steps, self.log.entries)

    def _check_failed(self, op: int) -> None:
        """I8, at the moment a record becomes ``failed``: nothing may have happened. With
        keys the service answers a repeat itself, so the rule is for the other two."""
        guaranteed = self.cfg.offers is Offers.NEITHER or (
            self.cfg.offers is Offers.READ_BACK and self.cfg.respect_bounds
        )
        if guaranteed and any(e.op == op for e in self.effects):
            self.violations.append(f"I8 operation {op} recorded as failed after an effect")

    def _check(self) -> None:
        v = self.violations
        guaranteed = self.cfg.offers is not Offers.READ_BACK or self.cfg.respect_bounds
        for i in range(self.cfg.operations):
            mine = [e for e in self.effects if e.op == i]
            if guaranteed and len(mine) > 1:
                v.append(f"I1 operation {i} has {len(mine)} effects")
            answers = [
                r
                for op, r in self.results
                if op == i and r.status in (Status.SUCCESS, Status.REPLAYED)
            ]
            if answers and len(mine) != 1 and guaranteed:
                v.append(f"I2 operation {i} reported success with {len(mine)} effects")
            if len({repr(r.response) for r in answers}) > 1:
                v.append(f"I4 operation {i} replays differ: {[r.response for r in answers]}")
            for r in answers:
                ref = (r.response or {}).get("reference")
                if ref != f"inv-{i}":
                    v.append(f"I5 operation {i} got the response of {ref}")
        for rec in self.store.records.values():
            if rec.state in (State.CLAIMED, State.SENT):
                v.append(f"I6 record left {rec.state.value} (attempt {rec.attempt})")
        if not verify(self.log.entries):
            v.append("I7 log chain broken")


class _FaultFree:
    """In the completer phase: every send succeeds at the shortest latency."""

    def __init__(self, inner: Chooser) -> None:
        self.inner = inner

    def choose(self, label: str, n: int) -> int:
        return 0


def simulate(cfg: SimConfig, chooser: Chooser | int) -> SimReport:
    """Run one schedule; ``chooser`` may be a seed."""
    ch = RandomChooser(chooser) if isinstance(chooser, int) else chooser
    return _Sim(cfg, ch).run()
