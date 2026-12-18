"""T011: the M1 rules hold for every service, and intended repeats are not suppressed."""

from __future__ import annotations

import pytest

from oncecall.check.clients import Status
from oncecall.check.run import SCENARIOS, run_scenario
from oncecall.faults.injector import Fault
from oncecall.world.services import ServiceMode

from .test_world_m1 import GUARANTEED

MODES = list(ServiceMode)


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
@pytest.mark.parametrize("mode", MODES)
def test_blind_duplicates_and_careful_does_not(scenario: str, mode: ServiceMode) -> None:
    for seed in range(30):
        blind = run_scenario("blind", scenario, mode, Fault.LOST_RESPONSE, seed)
        careful = run_scenario("careful", scenario, mode, Fault.LOST_RESPONSE, seed)
        assert blind.effects[0] == 2
        assert careful.effects[0] == 1
        assert not careful.wrong_success


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
@pytest.mark.parametrize(("mode", "fault"), sorted(GUARANTEED))
def test_careful_holds_in_guaranteed_cases(scenario: str, mode: ServiceMode, fault: Fault) -> None:
    for seed in range(10):
        r = run_scenario("careful", scenario, mode, fault, seed)
        assert max(r.effects) <= 1
        assert not r.wrong_success


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("fault", [Fault.NONE, Fault.LOST_RESPONSE, Fault.ERROR_THEN_SUCCESS])
def test_intended_repeats_both_happen(mode: ServiceMode, fault: Fault) -> None:
    """Two instalments with the same plan and amount are different intents."""
    r = run_scenario("careful", "two_instalments", mode, fault, 0)
    assert r.suppressed == 0
    assert r.effects[1] == 1
    assert r.outcomes[1].status is Status.DONE
    # The first is done, or held for a human when nothing can show what happened.
    first = r.outcomes[0].status
    assert (r.effects[0], first) in {(1, Status.DONE), (1, Status.UNKNOWN), (0, Status.UNKNOWN)}
    if mode is not ServiceMode.NO_KEYS:
        assert r.effects == (1, 1)
