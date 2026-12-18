"""The check badge (T176): what was seen, never "safe"; the README's badge is current."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from oncecall import cli
from oncecall.check import badge

ROOT = Path(__file__).resolve().parents[1]


def doc(result: str, *rounds: tuple[str, str]) -> dict[str, object]:
    reports = [{"keyless_retry": a, "same_key_retry": b} for a, b in rounds]
    return {"result": result, "reports": reports}


@pytest.mark.parametrize(
    ("d", "text", "colour"),
    [
        (doc("pass", ("safe", "safe"), ("safe", "not_applicable")), "0 of 3 repeat", "green"),
        (doc("pass", ("repeats", "safe")), "1 of 2 repeat", "amber"),
        (doc("fail", ("repeats", "repeats")), "2 of 2 repeat", "red"),
        (doc("inconclusive", ("no_effect", "no_effect")), "inconclusive", "grey"),
        (doc("error"), "error", "grey"),
    ],
)
def test_the_badge_says_what_was_seen(d, text, colour) -> None:
    assert badge.message(d) == (text, colour)
    out = badge.svg(d)
    assert text in out and badge.COLOURS[colour] in out
    assert "safe" not in re.sub(r'aria-label="[^"]*"|<title>.*?</title>', "", out)


def test_fault_rounds_count() -> None:
    d = doc("fail", ("safe", "safe"))
    d["reports"][0]["fault_rounds"] = {"duplicate_delivery": "repeats"}  # type: ignore[index]
    assert badge.message(d) == ("1 of 3 repeat", "red")


def test_the_readme_badge_is_what_check_writes_now(tmp_path, capsys) -> None:
    out = tmp_path / "b.svg"
    code = cli.main(
        [
            "check",
            "--preset",
            "payments",
            "--json",
            "--badge",
            str(out),
            "--stdio",
            "oncecall world --service payments --mode keys",
        ]
    )
    assert code == 0 and json.loads(capsys.readouterr().out)["result"] == "pass"
    committed = ROOT / "docs" / "media" / "check-badge.svg"
    assert out.read_text() == committed.read_text(), "rerun the command in check-badge.md"
    assert "docs/media/check-badge.svg" in (ROOT / "README.md").read_text()
