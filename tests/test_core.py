"""M4: keys, protocol, stores, log and the runner (no network; Postgres only in CI)."""

from __future__ import annotations

import os
import threading
from typing import Any

import pytest

from oncecall.core.keys import canonical, downstream_key, operation_key, request_hash
from oncecall.core.log import DecisionLog, verify
from oncecall.core.protocol import (
    Kind,
    Offers,
    Operation,
    Outcome,
    Record,
    State,
    Status,
    ToolConfig,
)
from oncecall.core.runner import Runner
from oncecall.core.store import MemoryStore, SQLiteStore, Store

ARGS = {"invoice_id": "inv-7", "amount_cents": 500, "currency": "EUR"}


def op(args: dict[str, Any] = ARGS, deadline: float = 0.0) -> Operation:
    key = operation_key("pay", args, task="t", effect="payment", business_key=["invoice_id"])
    return Operation(key, request_hash("pay", args), args, deadline)


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


class Service:
    """Scripted outcomes; counts effects; honours keys if asked."""

    def __init__(self, outcomes: list[str], keys: bool = True) -> None:
        self.outcomes = outcomes
        self.keys = keys
        self.effects: list[dict[str, Any]] = []
        self.seen: dict[str, dict[str, Any]] = {}
        self.sent_keys: list[str | None] = []

    def send(self, dk: str | None, args: dict[str, Any]) -> Outcome:
        self.sent_keys.append(dk)
        fate = self.outcomes.pop(0) if self.outcomes else "ok"
        if fate == "refused":
            return Outcome(Kind.NOT_EXECUTED, reason="refused")
        if fate == "timeout_before":
            return Outcome(Kind.AMBIGUOUS, reason="timeout")
        if self.keys and dk is not None and dk in self.seen:
            resp = self.seen[dk]
        else:
            resp = {"id": f"eff-{len(self.effects)}", "reference": args["invoice_id"]}
            self.effects.append(resp)
            if self.keys and dk is not None:
                self.seen[dk] = resp
        if fate == "lost":
            return Outcome(Kind.AMBIGUOUS, reason="lost response")
        return Outcome(Kind.SUCCESS, resp)

    def read(self, args: dict[str, Any]) -> Any:
        found = [e for e in self.effects if e["reference"] == args["invoice_id"]]
        return found[0] if found else None


def runner(store: Store, svc: Service, clock: Clock) -> Runner:
    return Runner(store, svc.send, svc.read, clock=clock, sleep=clock.sleep)


# keys ---------------------------------------------------------------------------


def test_canonical_ignores_order_and_spacing() -> None:
    assert canonical({"b": 1, "a": [1, 2]}) == canonical({"a": [1, 2], "b": 1})


def test_business_key_makes_a_rephrased_call_the_same_operation() -> None:
    a = operation_key("pay", ARGS, task="t", business_key=["invoice_id"])
    b = operation_key("pay", {**ARGS, "currency": "eur"}, task="t", business_key=["invoice_id"])
    assert a == b
    assert operation_key("pay", ARGS, task="t") != operation_key(
        "pay", {**ARGS, "currency": "eur"}, task="t"
    )
    assert a != operation_key("pay", ARGS, task="other", business_key=["invoice_id"])


def test_missing_business_field_is_an_error() -> None:
    with pytest.raises(ValueError, match="invoice_id"):
        operation_key("pay", {"amount_cents": 1}, task="t", business_key=["invoice_id"])


def test_downstream_key_is_fixed_per_operation() -> None:
    assert downstream_key("k") == downstream_key("k") != downstream_key("k2")


# protocol through the runner ----------------------------------------------------


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest) -> Store:
    return MemoryStore() if request.param == "memory" else SQLiteStore()


def test_success_then_replay(store: Store) -> None:
    clock, svc = Clock(), Service([])
    r = runner(store, svc, clock)
    cfg = ToolConfig(Offers.KEYS)
    first = r.call(cfg, op())
    second = r.call(cfg, op())
    assert first.status is Status.SUCCESS
    assert second.status is Status.REPLAYED and second.response == first.response
    assert len(svc.effects) == 1


def test_same_key_other_arguments_is_a_conflict(store: Store) -> None:
    clock, svc = Clock(), Service([])
    r = runner(store, svc, clock)
    cfg = ToolConfig(Offers.KEYS)
    r.call(cfg, op())
    changed = op({**ARGS, "amount_cents": 999})
    assert r.call(cfg, changed).status is Status.CONFLICT
    assert len(svc.effects) == 1


def test_ambiguous_with_keys_resends_the_same_key(store: Store) -> None:
    clock, svc = Clock(), Service(["lost"])
    result = runner(store, svc, clock).call(ToolConfig(Offers.KEYS), op())
    assert result.status is Status.SUCCESS
    assert len(svc.effects) == 1
    assert len(set(svc.sent_keys)) == 1 and svc.sent_keys[0] is not None


def test_ambiguous_without_key_or_read_back_is_held(store: Store) -> None:
    clock, svc = Clock(), Service(["lost"], keys=False)
    r = runner(store, svc, clock)
    result = r.call(ToolConfig(Offers.NEITHER), op())
    assert result.status is Status.HELD
    assert r.call(ToolConfig(Offers.NEITHER), op()).status is Status.HELD  # never retried
    assert len(svc.effects) == 1


def test_read_back_finds_the_effect_after_the_bound(store: Store) -> None:
    clock, svc = Clock(), Service(["lost"], keys=False)
    start = clock.t
    result = runner(store, svc, clock).call(ToolConfig(Offers.READ_BACK), op())
    assert result.status is Status.SUCCESS and len(svc.effects) == 1
    assert clock.t - start >= ToolConfig(Offers.READ_BACK).in_flight_bound


def test_read_back_sends_again_when_nothing_landed(store: Store) -> None:
    clock, svc = Clock(), Service(["timeout_before"], keys=False)
    result = runner(store, svc, clock).call(ToolConfig(Offers.READ_BACK), op())
    assert result.status is Status.SUCCESS and len(svc.effects) == 1


def test_refused_call_frees_the_key(store: Store) -> None:
    clock, svc = Clock(), Service(["refused"])
    r = runner(store, svc, clock)
    assert r.call(ToolConfig(Offers.KEYS), op()).status is Status.FAILED
    assert r.call(ToolConfig(Offers.KEYS), op()).status is Status.SUCCESS
    assert len(svc.effects) == 1


class DownStore(MemoryStore):
    def claim(self, record: Record) -> tuple[bool, Record]:
        raise ConnectionError("store unreachable")


def test_store_down_fails_closed() -> None:
    clock, svc = Clock(), Service([])
    result = runner(DownStore(), svc, clock).call(ToolConfig(Offers.KEYS), op())
    assert result.status is Status.STORE_DOWN and svc.effects == []


def test_valid_lease_makes_a_second_caller_wait_then_give_up() -> None:
    store, clock = MemoryStore(), Clock()
    o = op(deadline=clock.t + 3)
    store.claim(Record(o.key, o.request_hash, State.SENT, 1, clock.t + 30))
    result = runner(store, Service([]), clock).call(ToolConfig(Offers.KEYS), o)
    assert result.status is Status.IN_PROGRESS


def test_expired_lease_on_a_sent_record_reconciles_instead_of_sending_blindly() -> None:
    store, clock = MemoryStore(), Clock()
    svc = Service([], keys=False)
    o = op()
    svc.effects.append({"id": "eff-0", "reference": "inv-7"})  # the crashed worker's effect
    store.claim(Record(o.key, o.request_hash, State.SENT, 1, clock.t - 1, sent_at=clock.t - 60))
    result = runner(store, svc, clock).call(ToolConfig(Offers.READ_BACK), o)
    assert result.status is Status.REPLAYED or result.status is Status.SUCCESS
    assert len(svc.effects) == 1 and svc.sent_keys == []


def test_crash_at_every_step_then_recovery_keeps_one_effect() -> None:
    """Stop the protocol after each action in turn; a later caller must finish it."""
    from oncecall.core.protocol import call

    for crash_after in range(1, 12):
        store, clock, svc = SQLiteStore(), Clock(), Service(["lost"])
        cfg = ToolConfig(Offers.KEYS)
        r = runner(store, svc, clock)
        gen = call(cfg, op())
        reply: Any = None
        for _ in range(crash_after):
            try:
                action = gen.send(reply)
            except StopIteration:
                break
            reply = r._do(action)
        gen.close()  # the worker dies here
        clock.t += cfg.lease_seconds + 1
        result = r.call(cfg, op())
        assert result.status in (Status.SUCCESS, Status.REPLAYED), crash_after
        assert len(svc.effects) == 1, crash_after


def test_sqlite_claim_has_one_winner_under_threads(tmp_path: Any) -> None:
    store = SQLiteStore(tmp_path / "s.db")
    o = op()
    wins: list[bool] = []

    def claim() -> None:
        won, _ = store.claim(Record(o.key, o.request_hash, State.CLAIMED, 1, 0.0))
        wins.append(won)

    threads = [threading.Thread(target=claim) for _ in range(30)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert wins.count(True) == 1


# log ----------------------------------------------------------------------------


def test_log_chain_detects_an_edit(tmp_path: Any) -> None:
    log = DecisionLog(tmp_path / "log.jsonl")
    for i in range(3):
        log.append({"event": "x", "i": i})
    assert verify(DecisionLog(tmp_path / "log.jsonl").entries)
    entries = [dict(e) for e in log.entries]
    entries[1]["i"] = 99
    assert not verify(entries)
    assert not verify([entries[0], entries[2]])


# Postgres (CI) --------------------------------------------------------------------

PG = os.environ.get("ONCECALL_TEST_POSTGRES_URL")


@pytest.mark.skipif(not PG, reason="needs ONCECALL_TEST_POSTGRES_URL (set in CI)")
def test_postgres_fifty_concurrent_claims_have_one_winner() -> None:
    from oncecall.core.store_postgres import PostgresStore

    assert PG is not None
    setup = PostgresStore(PG)
    setup.conn.execute("DELETE FROM oncecall_records")
    o = op()
    wins: list[bool] = []
    barrier = threading.Barrier(50)

    def claim() -> None:
        s = PostgresStore(PG)
        barrier.wait()
        won, _ = s.claim(Record(o.key, o.request_hash, State.CLAIMED, 1, 0.0))
        wins.append(won)
        s.close()

    threads = [threading.Thread(target=claim) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert wins.count(True) == 1


@pytest.mark.skipif(not PG, reason="needs ONCECALL_TEST_POSTGRES_URL (set in CI)")
def test_postgres_runs_the_protocol() -> None:
    from oncecall.core.store_postgres import PostgresStore

    assert PG is not None
    store = PostgresStore(PG)
    store.conn.execute("DELETE FROM oncecall_records")
    clock, svc = Clock(), Service(["lost"])
    r = runner(store, svc, clock)
    assert r.call(ToolConfig(Offers.KEYS), op()).status is Status.SUCCESS
    assert r.call(ToolConfig(Offers.KEYS), op()).status is Status.REPLAYED
    assert len(svc.effects) == 1
    o = op()
    assert not store.cas(o.key, 99, Record(o.key, o.request_hash, State.DONE, 100, 0.0))


def test_purge_keeps_unknown_and_in_progress_records(store: Store) -> None:
    for i, state in enumerate(State):
        store.claim(Record(f"k{i}", "h", state, 1, 10.0))
    assert store.purge(before=20.0) == 2
    left = {store.get(f"k{i}").state for i in range(len(State)) if store.get(f"k{i}")}  # type: ignore[union-attr]
    assert left == {State.CLAIMED, State.SENT, State.UNKNOWN}
