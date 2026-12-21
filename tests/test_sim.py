"""M4: the simulator checks the reference, catches the five seeded bugs, and keeps the
documented read-back limit true (B7)."""

from __future__ import annotations

import collections

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from oncecall.core.protocol import Flags, Offers
from oncecall.sim import SimConfig, simulate

SEEDS = range(120)


@pytest.mark.parametrize("offers", list(Offers))
def test_reference_keeps_every_invariant(offers: Offers) -> None:
    for seed in SEEDS:
        report = simulate(SimConfig(offers=offers), seed)
        assert report.ok, (seed, report.violations)


def test_reference_keeps_them_with_the_store_going_down() -> None:
    for seed in SEEDS:
        report = simulate(SimConfig(offers=Offers.KEYS, store_down_one_in=6), seed)
        assert report.ok, (seed, report.violations)


def test_faults_actually_happen() -> None:
    events: collections.Counter[str] = collections.Counter()
    for seed in range(40):
        for e in simulate(SimConfig(offers=Offers.READ_BACK), seed).log:
            events[e["event"]] += 1
    for kind in ("ambiguous", "take_over", "resend_after_read_back", "failed", "done"):
        assert events[kind] > 0, kind


class DrawChooser:
    def __init__(self, data: st.DataObject) -> None:
        self.data = data

    def choose(self, label: str, n: int) -> int:
        return int(self.data.draw(st.integers(0, n - 1), label=label))


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(data=st.data(), offers=st.sampled_from(list(Offers)))
def test_property_any_schedule_keeps_the_invariants(data: st.DataObject, offers: Offers) -> None:
    report = simulate(SimConfig(offers=offers, store_down_one_in=10), DrawChooser(data))
    assert report.ok, report.violations


# The seeded bugs: (flags, a service mode where the bug matters, extra config).
BUGS = {
    "no_write_ahead": (Flags(no_write_ahead=True), Offers.KEYS, {}),
    "blind_retry_on_takeover": (Flags(blind_retry_on_takeover=True), Offers.READ_BACK, {}),
    "non_atomic_claim": (Flags(non_atomic_claim=True), Offers.NEITHER, {}),
    "fresh_key_after_timeout": (Flags(fresh_key_after_timeout=True), Offers.KEYS, {}),
    "fail_open": (Flags(fail_open=True), Offers.NEITHER, {"store_down_one_in": 6}),
}


@pytest.mark.parametrize("name", sorted(BUGS))
def test_each_seeded_bug_is_caught(name: str) -> None:
    flags, offers, extra = BUGS[name]
    for seed in range(300):
        if not simulate(SimConfig(offers=offers, flags=flags, **extra), seed).ok:
            return
    pytest.fail(f"the simulator did not catch {name} in 300 seeds")


def test_known_limit_read_back_duplicates_when_the_bound_is_broken() -> None:
    """DESIGN.md: read-back gives at most one effect only while late commits and
    pauses stay under the bound. Seed 1 breaks it; this keeps the limit documented."""
    report = simulate(SimConfig(offers=Offers.READ_BACK, respect_bounds=False), 1)
    counts = collections.Counter(e.op for e in report.effects)
    assert max(counts.values()) > 1


def test_same_seed_same_schedule() -> None:
    a = simulate(SimConfig(offers=Offers.KEYS), 7)
    b = simulate(SimConfig(offers=Offers.KEYS), 7)
    assert a.log == b.log and a.steps == b.steps


def test_read_back_bound_must_cover_pauses() -> None:
    """docs/BUGS_FOUND.md: late commits up to 0.9 of the bound plus pauses before the
    send break read-back (seed 1715)."""
    report = simulate(SimConfig(offers=Offers.READ_BACK, late_commit_max=0.9, answered_one_in=0,
                                unclear_one_in=0), 1715)  # fmt: skip
    assert any(v.startswith("I1") for v in report.violations)


@pytest.mark.parametrize(
    ("offers", "safe"), [(Offers.KEYS, True), (Offers.READ_BACK, False), (Offers.NEITHER, False)]
)
def test_retry_after_the_record_expired(offers: Offers, safe: bool) -> None:
    """key_expired: once a finished record is purged, a late retry is a new operation
    to the caller. Only a service that still knows the key keeps it to one effect."""
    duplicated = 0
    for seed in range(40):
        report = simulate(SimConfig(offers=offers, retry_after_expiry=True), seed)
        duplicated += any(v.startswith("I1") for v in report.violations)
    assert (duplicated == 0) == safe, duplicated
