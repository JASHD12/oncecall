"""T120: presets, JSON output and the shareable report of `oncecall check`."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

from oncecall.check import report
from oncecall.check.mcp_check import Outcome, ToolReport, Verdict, load_config
from oncecall.cli import main


@pytest.mark.parametrize("name", report.PRESETS)
def test_every_preset_loads(name: str) -> None:
    cases = load_config(report.preset_path(name))
    assert cases and cases[0].probe and cases[0].key_argument == "idempotency_key"


def test_unknown_preset_is_refused() -> None:
    with pytest.raises(ValueError):
        report.preset_path("nope")


def _reports() -> list[ToolReport]:
    return [
        ToolReport(
            "pay_invoice",
            Verdict.REPEATS,
            Verdict.SAFE,
            {},
            False,
            fault_rounds={"late_commit, same key": Verdict.SAFE},
        ),
        ToolReport("refund", Verdict.SAFE, Verdict.NOT_APPLICABLE, {"idempotentHint": True}, True),
    ]


def test_markdown_and_html_reports_hold_the_table() -> None:
    day = dt.date(2026, 12, 16)
    md = report.render(_reports(), target="http://x/mcp", command="oncecall check --url http://x/mcp",
                       result=Outcome.FAIL, today=day)  # fmt: skip
    assert "| pay_invoice | retry, no key | repeats |" in md
    assert "| pay_invoice | late_commit, same key | safe |" in md
    assert "| refund | declared hints | false |" in md
    assert "Result: **fail**" in md and "2026-12-16" in md and "not a certification" in md
    page = report.render(_reports(), target="<x>", command="c", result=Outcome.PASS,
                         fmt="html", today=day)  # fmt: skip
    assert page.startswith("<!DOCTYPE html>") and "&lt;x&gt;" in page and "<x>" not in page
    assert "<td class='repeats'>repeats</td>" in page


def test_cli_preset_json_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    truth = tmp_path / "truth.jsonl"
    cmd = f"{sys.executable} -m oncecall.cli world --service payments --mode keys --truth {truth}"
    out = tmp_path / "report.md"
    code = main(["check", "--stdio", cmd, "--preset", "payments", "--json", "--report", str(out)])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["result"] == "pass" and data["repeats"] == 1
    assert data["reports"][0]["same_key_retry"] == "safe"
    assert "| pay_invoice | retry, no key | repeats |" in out.read_text()
