"""The library harness is proved on the reference and its five broken variants (T053)."""

from __future__ import annotations

import pytest

from oncecall.harness.adapters import BUGS
from oncecall.harness.cases import CASES, run_all, run_case


def test_the_reference_is_safe_except_the_known_expiry_limit() -> None:
    verdicts = {(r.setting, r.case): r.verdict for r in run_all("reference")}
    expected = {(s, c): "safe" for s in ("neither", "keys") for c in CASES}
    expected[("neither", "expired")] = "repeats"  # DESIGN.md: only keys survive expiry
    assert verdicts == expected


EXPOSED_BY = {
    "no_write_ahead": ("neither", "killed"),
    "blind_retry_on_takeover": ("neither", "killed"),
    "non_atomic_claim": ("neither", "concurrent"),
    "fresh_key_after_timeout": ("keys", "killed"),
    "fail_open": ("neither", "store_down"),
}


@pytest.mark.parametrize("bug", BUGS)
def test_each_seeded_bug_shows(bug: str) -> None:
    setting, case = EXPOSED_BY[bug]
    result = run_case(f"reference+{bug}", setting, case)
    assert result.verdict == "repeats", result.calls
    assert result.effects == 2
