"""M1 checks: the world, the fault injector and the scripted clients.

Done when (plan B11, M1): a blind retrier duplicates in every ``lost_response``
run, a careful one in none; same seed, same result.
"""

from __future__ import annotations

import pytest

from oncecall.check.clients import Status
from oncecall.check.run import run_payment
from oncecall.faults.injector import Fault
from oncecall.world.services import (
    GroundTruth,
    KeyConflictError,
    Payments,
    ServiceMode,
    ValidationError,
)

SEEDS = range(100)
MODES = list(ServiceMode)


@pytest.mark.parametrize("mode", MODES)
def test_blind_retrier_duplicates_in_every_lost_response_run(mode: ServiceMode) -> None:
    for seed in SEEDS:
        result = run_payment("blind", mode, Fault.LOST_RESPONSE, seed)
        assert result.effects == (2,), (mode, seed)
        assert result.outcome.status is Status.DONE  # and it reports success


@pytest.mark.parametrize("mode", MODES)
def test_careful_client_never_duplicates_a_lost_response(mode: ServiceMode) -> None:
    for seed in SEEDS:
        result = run_payment("careful", mode, Fault.LOST_RESPONSE, seed)
        assert result.effects == (1,), (mode, seed)
        assert not result.wrong_success


def test_careful_client_without_keys_or_lookup_holds_instead_of_guessing() -> None:
    result = run_payment("careful", ServiceMode.NO_KEYS, Fault.LOST_RESPONSE, 0)
    assert result.outcome.status is Status.UNKNOWN
    assert result.effects == (1,)


@pytest.mark.parametrize("fault", list(Fault))
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("client", ["blind", "careful"])
def test_same_seed_same_result(client: str, mode: ServiceMode, fault: Fault) -> None:
    for seed in (0, 7, 42):
        a = run_payment(client, mode, fault, seed)  # type: ignore[arg-type]
        b = run_payment(client, mode, fault, seed)  # type: ignore[arg-type]
        assert a == b


GUARANTEED = {
    # (mode, fault) pairs where the careful client may not duplicate or claim a
    # false success. The pairs left out are the documented limits tested below.
    (m, f)
    for m in MODES
    for f in Fault
    if not (f is Fault.DUPLICATE_DELIVERY and not m.honours_keys)
    and not (f is Fault.ERROR_AFTER_COMMIT and m is ServiceMode.KEYS_FRESH_AFTER_5XX)
}


@pytest.mark.parametrize(("mode", "fault"), sorted(GUARANTEED))
def test_careful_client_holds_in_the_guaranteed_cases(mode: ServiceMode, fault: Fault) -> None:
    for seed in range(50):
        result = run_payment("careful", mode, fault, seed, in_flight_bound=5, max_late_steps=5)
        assert max(result.effects) <= 1, (mode, fault, seed)
        assert not result.wrong_success, (mode, fault, seed)


def test_known_limit_read_back_before_a_late_commit_lands() -> None:
    """Read-back is safe only if in-flight time stays under the configured bound."""
    results = [
        run_payment(
            "careful",
            ServiceMode.LOOKUP_ONLY,
            Fault.LATE_COMMIT,
            s,
            in_flight_bound=1,
            max_late_steps=8,
        )
        for s in range(50)
    ]
    assert any(r.duplicated for r in results)


def test_known_limit_key_forgotten_after_5xx() -> None:
    """A service that forgets a key after a 5xx repeats the effect on a same-key retry."""
    result = run_payment("careful", ServiceMode.KEYS_FRESH_AFTER_5XX, Fault.ERROR_AFTER_COMMIT, 0)
    assert result.duplicated


def test_known_limit_network_duplicate_without_server_keys() -> None:
    """A request delivered twice is repeated by any service that ignores keys."""
    result = run_payment("careful", ServiceMode.LOOKUP_ONLY, Fault.DUPLICATE_DELIVERY, 0)
    assert result.duplicated


def test_same_key_different_arguments_is_a_conflict() -> None:
    svc = Payments(GroundTruth(), ServiceMode.KEYS)
    args = {"invoice_id": "i", "amount_cents": 1, "currency": "EUR"}
    svc.commit("pay_invoice", args, 0, "k")
    with pytest.raises(KeyConflictError):
        svc.commit("pay_invoice", {**args, "amount_cents": 2}, 0, "k")
    assert svc.truth.count("payments", "pay_invoice", "i") == 1


def test_validation_error_executes_nothing() -> None:
    svc = Payments(GroundTruth(), ServiceMode.NO_KEYS)
    with pytest.raises(ValidationError):
        svc.commit("pay_invoice", {"invoice_id": "i"}, 0)
    assert svc.truth.effects == []
