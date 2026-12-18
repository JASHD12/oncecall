"""Selection of audit targets: every package above the cut has a written decision."""

from __future__ import annotations

from oncecall import selection

REVIEW = {
    "cut_npm": 100,
    "npm": [
        {"package": "lib", "decision": "library"},
        {"package": "srv", "decision": "target", "target": "memory"},
    ],
    "pypi": [{"package": "py", "decision": "excluded", "reason": "read-only"}],
}
RAW = {"date": "2026-12-16", "npm": {"lib": 500, "srv": 200, "small": 5}, "pypi": {"py": 7}}


def test_render_lists_reviewed_packages_in_download_order() -> None:
    md = selection.render(RAW, REVIEW)
    assert md.index("`lib`") < md.index("`srv`")
    assert "`small`" not in md  # below the cut
    assert "audited (`audit/targets/memory.toml`)" in md
    assert "excluded: read-only" in md


def test_unreviewed_package_above_the_cut_stops_the_page() -> None:
    raw = {**RAW, "npm": {**RAW["npm"], "new-server": 1000}}
    problems = selection.check(raw, REVIEW)
    assert any("new-server" in p for p in problems)


def test_exclusion_needs_a_reason_and_target_needs_a_file() -> None:
    review = {
        **REVIEW,
        "pypi": [
            {"package": "py", "decision": "excluded"},
            {"package": "q", "decision": "target", "target": "no-such-target"},
        ],
    }
    problems = selection.check(RAW, review)
    assert any("without a reason" in p for p in problems)
    assert any("no-such-target" in p for p in problems)


def test_committed_review_names_existing_targets() -> None:
    review = selection.load_review()
    empty = {"date": "x", "npm": {}, "pypi": {}}
    assert selection.check(empty, review) == []
