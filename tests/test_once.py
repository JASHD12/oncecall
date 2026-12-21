"""``@once`` against the simulated payments service under the hard cases (T051)."""

from __future__ import annotations

import contextlib
from typing import Any

import anyio
import pytest

from oncecall.core.protocol import Offers, ToolConfig
from oncecall.core.store import MemoryStore, SQLiteStore
from oncecall.once import Conflict, Held, StoreUnavailable, once
from oncecall.world.services import GroundTruth, Payments, ServiceMode, ValidationError

FAST = {"in_flight_bound": 0.01, "poll_seconds": 0.0}


class Faulty:
    """The payments service behind an unreliable link. ``fault`` hits the first send."""

    def __init__(self, mode: ServiceMode, fault: str | None) -> None:
        self.truth = GroundTruth()
        self.service = Payments(self.truth, mode)
        self.fault, self.sends, self.pending = fault, 0, []  # type: ignore[var-annotated]

    def pay(self, invoice_id: str, amount_cents: int, key: str | None = None) -> dict[str, Any]:
        self.sends += 1
        args = {"invoice_id": invoice_id, "amount_cents": amount_cents, "currency": "EUR"}
        first, self.fault = self.fault, None
        if first == "late_commit":  # times out now, commits a moment later
            self.pending.append((args, key))
            raise TimeoutError("504 from the gateway")
        response = self.service.commit("pay_invoice", args, self.sends, key)
        if first == "lost_response":
            raise TimeoutError("read timed out")
        if first == "error_after_commit":
            raise ConnectionError("502 bad gateway")
        return response

    def settle_late(self, _seconds: float = 0.0) -> None:
        """The late commit lands while the caller waits out the in-flight bound."""
        while self.pending:
            args, key = self.pending.pop()
            self.service.commit("pay_invoice", args, self.sends, key)

    def lookup(self, a: dict[str, Any]) -> Any:
        self.settle_late()
        found = self.service.lookup("pay_invoice", a["invoice_id"])
        return {"ids": found} if found else None

    @property
    def effects(self) -> int:
        return self.truth.count("payments", "pay_invoice", "inv-1")


def protect(world: Faulty, offers: str, store: Any = None, **extra: Any) -> Any:
    kwargs: dict[str, Any] = {
        "offers": offers,
        "business_key": ["invoice_id"],
        "not_executed": (ValidationError,),
        "config": ToolConfig(Offers(offers), **FAST),
        "sleep": world.settle_late,
    }
    if offers == "keys":
        kwargs["key_argument"] = "key"
    if offers == "read_back":
        kwargs["read_back"] = world.lookup
    kwargs.update(extra)

    @once(store or MemoryStore(), **kwargs)
    def pay(invoice_id: str, amount_cents: int, key: str | None = None) -> Any:
        return world.pay(invoice_id, amount_cents, key)

    return pay


HARD = ["lost_response", "error_after_commit", "late_commit"]
SAFE = [("keys", ServiceMode.KEYS), ("read_back", ServiceMode.LOOKUP_ONLY)]


@pytest.mark.parametrize("fault", HARD)
@pytest.mark.parametrize(("offers", "mode"), SAFE)
def test_one_effect_when_the_service_allows_reconciling(
    offers: str, mode: ServiceMode, fault: str
) -> None:
    world = Faulty(mode, fault)
    pay = protect(world, offers)
    first = pay("inv-1", 100)
    again = pay("inv-1", 100)  # the caller retries anyway
    world.settle_late()  # a late commit that has not landed yet lands now
    assert world.effects == 1
    assert first == again
    assert first is not None


@pytest.mark.parametrize("fault", ["lost_response", "error_after_commit"])
def test_without_keys_or_read_back_the_call_is_held_not_repeated(fault: str) -> None:
    world = Faulty(ServiceMode.NO_KEYS, fault)
    pay = protect(world, "neither")
    for _ in range(3):
        with pytest.raises(Held) as info:
            pay("inv-1", 100)
    assert world.effects == 1
    assert info.value.key


def test_known_limit_a_commit_later_than_the_bound_repeats_with_read_back() -> None:
    """DESIGN.md: read-back is safe only if in-flight time stays under the bound."""
    world = Faulty(ServiceMode.LOOKUP_ONLY, "late_commit")
    pay = protect(world, "read_back", read_back=lambda a: world.service.lookup(
        "pay_invoice", a["invoice_id"]) or None, sleep=lambda _s: None)  # fmt: skip
    pay("inv-1", 100)
    world.settle_late()  # lands after the read-back found nothing
    assert world.effects == 2


def test_the_same_function_unprotected_repeats() -> None:
    world = Faulty(ServiceMode.LOOKUP_ONLY, "lost_response")
    for _ in range(2):
        with contextlib.suppress(TimeoutError):
            world.pay("inv-1", 100)
    assert world.effects == 2


def test_different_arguments_for_the_same_invoice_conflict() -> None:
    world = Faulty(ServiceMode.KEYS, None)
    pay = protect(world, "keys")
    pay("inv-1", 100)
    with pytest.raises(Conflict):
        pay("inv-1", 999)
    assert world.effects == 1


def test_a_validation_error_is_raised_as_itself_and_nothing_happened() -> None:
    world = Faulty(ServiceMode.KEYS, None)
    store = MemoryStore()

    @once(store, offers="keys", key_argument="key", not_executed=(ValidationError,),
          config=ToolConfig(Offers.KEYS, **FAST))  # fmt: skip
    def bad(invoice_id: str, key: str | None = None) -> Any:
        return world.service.commit("pay_invoice", {"invoice_id": invoice_id}, 0, key)

    with pytest.raises(ValidationError):
        bad("inv-1")
    assert world.effects == 0


def test_store_down_fails_closed() -> None:
    class Down(MemoryStore):
        def claim(self, record: Any) -> Any:
            raise OSError("disk gone")

    world = Faulty(ServiceMode.KEYS, None)
    pay = protect(world, "keys", store=Down())
    with pytest.raises(StoreUnavailable):
        pay("inv-1", 100)
    assert world.sends == 0


def test_survives_a_process_restart_with_a_file_store(tmp_path: Any) -> None:
    world = Faulty(ServiceMode.KEYS, None)
    path = tmp_path / "once.db"
    first = protect(world, "keys", store=SQLiteStore(str(path)))("inv-1", 100)
    again = protect(world, "keys", store=SQLiteStore(str(path)))("inv-1", 100)
    assert world.effects == 1
    assert first == again


def test_async_functions_are_protected_too() -> None:
    world = Faulty(ServiceMode.LOOKUP_ONLY, "lost_response")

    async def lookup(a: dict[str, Any]) -> Any:
        return world.lookup(a)

    @once(MemoryStore(), offers="read_back", business_key=["invoice_id"], read_back=lookup,
          config=ToolConfig(Offers.READ_BACK, **FAST))  # fmt: skip
    async def pay(invoice_id: str, amount_cents: int) -> Any:
        await anyio.sleep(0)
        return world.pay(invoice_id, amount_cents)

    async def main() -> None:
        await pay("inv-1", 100)
        await pay("inv-1", 100)

    anyio.run(main)
    assert world.effects == 1


def test_bad_configs_are_refused() -> None:
    with pytest.raises(ValueError, match="key_argument"):
        once(MemoryStore(), offers="keys")
    with pytest.raises(ValueError, match="read_back"):
        once(MemoryStore(), offers="read_back")


def test_a_refused_call_can_be_corrected() -> None:
    """A call that failed without effect may come back with other arguments."""
    done: list[int] = []

    @once(MemoryStore(), business_key=["invoice_id"])
    def pay(invoice_id: str, amount: int) -> str:
        if amount <= 0:
            raise ValueError("amount must be positive")
        done.append(amount)
        return "paid"

    with pytest.raises(ValueError, match="positive"):
        pay("inv-1", -5)
    assert pay("inv-1", 500) == "paid"
    with pytest.raises(Conflict, match="the first call is done"):
        pay("inv-1", 700)
    assert done == [500]


def test_a_failing_read_back_holds_the_call() -> None:
    sent: list[str] = []

    def look(_: dict[str, Any]) -> Any:
        raise ConnectionError("look-up down")

    cfg = ToolConfig(Offers.READ_BACK, in_flight_bound=0.0, poll_seconds=0.0)

    @once(MemoryStore(), offers="read_back", read_back=look, config=cfg)
    def pay(invoice_id: str) -> str:
        sent.append(invoice_id)
        raise TimeoutError("no answer")

    with pytest.raises(Held, match="look-up down"):
        pay("inv-1")
    assert sent == ["inv-1"]
