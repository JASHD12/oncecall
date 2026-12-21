"""T178, T179: numbers in the private drafts are checked against the site's data."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("draft_numbers", ROOT / "scripts/draft_numbers.py")
assert spec and spec.loader
un = importlib.util.module_from_spec(spec)
sys.modules["draft_numbers"] = un
spec.loader.exec_module(un)

SITE = {
    "audit": {
        "summary": {"targets": 3, "repeats, no claim": 2},
        "repeated": [
            {"server": "srv-a", "version": "1.0", "case": "put"},
            {"server": "srv-a", "version": "1.0", "case": "sql (INSERT)"},
        ],
    },
    "frameworks": {"rows": [{"framework": "f", "option": "retry", "effects": 2}]},
}
NOTE = (
    "---\nserver: srv-a\nversion: 1.0\ncases: put; sql (INSERT)\n---\nBoth `put` and sql repeat.\n"
)
CLAIMS = """
[[claim]]
file = "comment.md"
text = "3 servers"
value = "audit.summary.targets"

[[allow]]
file = "comment.md"
text = "14 days"
"""


def make(tmp: Path, comment: str, note: str = NOTE, claims: str = CLAIMS) -> Path:
    folder = tmp / "upstream"
    (folder / "servers").mkdir(parents=True)
    (folder / "servers/srv-a.md").write_text(note)
    (folder / "comment.md").write_text(comment)
    (folder / "claims.toml").write_text(claims)
    (tmp / "d.toml").write_text(
        '[[project]]\nname = "hidden-lib"\nstatus = "reported"\nsent = ""\nnames = ["hidden_lib"]\n'
    )
    return folder


def run(tmp: Path, comment: str, **kw: str) -> list[str]:
    return list(un.check(make(tmp, comment, **kw), SITE, tmp / "d.toml"))


def test_matching_drafts_pass(tmp_path: Path) -> None:
    text = "Of 3 servers, see issue 3394 and SEP-2575 (2026-07-28, v1.2.3), wait 14 days.\n"
    assert run(tmp_path, text) == []


def test_a_wrong_or_unchecked_number_fails(tmp_path: Path) -> None:
    claims = CLAIMS.replace("3 servers", "4 servers")
    problems = run(tmp_path, "Of 4 servers, 7 repeated.\n", claims=claims)
    assert any("says [4]" in p for p in problems)
    assert any("number 7" in p for p in problems)


def test_notes_must_match_the_repeated_cases(tmp_path: Path) -> None:
    note = NOTE.replace("; sql (INSERT)", "")
    problems = run(tmp_path, "Of 3 servers.\n", note=note)
    assert any("cases ['put']" in p for p in problems)


def test_libraries_under_h12_are_never_named(tmp_path: Path) -> None:
    problems = run(tmp_path, "Of 3 servers, unlike hidden_lib.\n")
    assert any("may not be named" in p for p in problems)


def test_the_public_copy_has_nothing_to_check(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert un.main(["--folder", str(tmp_path / "absent")]) == 0
    assert "nothing to check" in capsys.readouterr().out


def test_overlapping_claims_cover_one_phrase(tmp_path: Path) -> None:
    claim = '\n[[claim]]\nfile = "comment.md"\ntext = "{}"\nvalue = "{}"\n'
    claims = CLAIMS + claim.format("2 of", "audit.summary.repeats, no claim")
    claims += claim.format("of 3 servers", "audit.summary.targets")
    assert run(tmp_path, "In 2 of 3 servers, then 14 days.\n", claims=claims) == []


def test_a_work_plan_is_no_draft_but_its_names_still_count(tmp_path: Path) -> None:
    folder = make(tmp_path, "Of 3 servers.\n")
    plan = folder / next(iter(un.WORK_PLANS))
    plan.write_text("Run 5000 seeds.\n")
    assert un.check(folder, SITE, tmp_path / "d.toml") == []
    plan.write_text("Unlike hidden_lib.\n")
    problems = un.check(folder, SITE, tmp_path / "d.toml")
    assert any("may not be named" in p for p in problems)
