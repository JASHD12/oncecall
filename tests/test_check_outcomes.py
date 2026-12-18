"""T182: four outcomes for `oncecall check`, each with its exit code.

error 2 > fail 1 > inconclusive 3 > pass 0. A run that observed nothing never passes.
"""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

import pytest

from oncecall.check.mcp_check import Outcome, ToolReport, Verdict, outcome
from oncecall.cli import main

PAY = 'arguments = { invoice_id = "inv-{tag}", amount_cents = 5, currency = "EUR" }\n'


def world(tmp_path: Path, mode: str = "keys", *extra: str) -> str:
    truth = tmp_path / "truth.jsonl"
    flags = " ".join(extra)
    return (
        f"{sys.executable} -m oncecall.cli world --service payments --mode {mode} "
        f"--truth {truth} {flags}"
    )


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, dict[str, object]]:
    code = main(["check", *args, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_clean_run_passes_with_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, data = run(capsys, "--stdio", world(tmp_path), "--preset", "payments")
    assert (code, data["result"]) == (0, "pass")
    assert data["no_evidence"] == []


def test_false_hint_fails_with_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cmd = world(tmp_path, "keys", "--claim-idempotent")
    code, data = run(capsys, "--stdio", cmd, "--preset", "payments")
    assert (code, data["result"]) == (1, "fail")


def test_every_probe_wrong_is_inconclusive_with_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "wrong.toml"
    # The probe counts lines for a reference that is never written: it sees no effect.
    config.write_text(
        f'[[tool]]\nname = "pay_invoice"\n{PAY}key_argument = "idempotency_key"\n'
        '[tool.probe]\nfile = "truth.jsonl"\nmatch = { reference = "nothing-{tag}" }\n'
    )
    code, data = run(capsys, "--stdio", world(tmp_path), "--config", str(config))
    assert (code, data["result"]) == (3, "inconclusive")
    reports = data["reports"]
    assert isinstance(reports, list) and reports[0]["keyless_retry"] == "no_effect"
    assert data["no_evidence"] == [
        "pay_invoice: retry, no key (no_effect)",
        "pay_invoice: retry, same key (no_effect)",
    ]


def test_probe_that_fails_is_inconclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # no_keys offers no lookup tool, so the preset's probe errors.
    code, data = run(capsys, "--stdio", world(tmp_path, "no_keys"), "--preset", "payments")
    assert (code, data["result"]) == (3, "inconclusive")


def test_no_probe_is_inconclusive_unless_optional(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "noprobe.toml"
    config.write_text(f'[[tool]]\nname = "pay_invoice"\n{PAY}')
    code, data = run(capsys, "--stdio", world(tmp_path), "--config", str(config))
    assert (code, data["result"]) == (3, "inconclusive")
    reports = data["reports"]
    assert isinstance(reports, list)
    assert (reports[0]["keyless_retry"], reports[0]["same_key_retry"]) == (
        "no_probe",
        "not_applicable",
    )
    config.write_text(f'[[tool]]\nname = "pay_invoice"\noptional = true\n{PAY}')
    code, data = run(capsys, "--stdio", world(tmp_path), "--config", str(config))
    assert (code, data["result"]) == (0, "pass")


def test_server_down_is_an_error_with_2(capsys: pytest.CaptureFixture[str]) -> None:
    with socket.socket() as s:  # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    code, data = run(capsys, "--url", url, "--preset", "payments", "--timeout", "3")
    assert (code, data["result"]) == (2, "error")
    assert "could not execute" in str(data["error"])


@pytest.mark.parametrize(
    "text",
    ["not toml [", "[[tool]]\narguments = {}\n", '[[tool]]\nname = "x"\n[tool.probe]\nx = 1\n'],
)
def test_invalid_config_is_an_error_with_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    config = tmp_path / "bad.toml"
    config.write_text(text)
    code, data = run(capsys, "--stdio", "true", "--config", str(config))
    assert (code, data["result"]) == (2, "error")
    assert str(data["error"]).startswith("invalid config")


def test_strict_fails_a_keyless_repeat(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cmd = world(tmp_path)
    assert run(capsys, "--stdio", cmd, "--preset", "payments")[0] == 0
    assert run(capsys, "--stdio", cmd, "--preset", "payments", "--strict")[0] == 1


def report(keyless: Verdict, keyed: Verdict, hint_false: bool = False, **kw: object) -> ToolReport:
    return ToolReport("t", keyless, keyed, {}, hint_false, **kw)  # type: ignore[arg-type]


def test_order_fail_before_inconclusive_before_pass() -> None:
    clean = report(Verdict.SAFE, Verdict.SAFE)
    blind = report(Verdict.NO_EFFECT, Verdict.NOT_APPLICABLE)
    false_claim = report(Verdict.REPEATS, Verdict.NOT_APPLICABLE, hint_false=True)
    assert outcome([clean]) is Outcome.PASS
    assert outcome([clean, blind]) is Outcome.INCONCLUSIVE
    assert outcome([blind, false_claim]) is Outcome.FAIL
    assert outcome([report(Verdict.REPEATS, Verdict.NOT_APPLICABLE)]) is Outcome.PASS
    assert outcome([report(Verdict.REPEATS, Verdict.NOT_APPLICABLE)], strict=True) is Outcome.FAIL
    gap = report(Verdict.SAFE, Verdict.SAFE, fault_rounds={"late_commit": Verdict.ERROR})
    assert outcome([gap]) is Outcome.INCONCLUSIVE
    assert outcome([report(Verdict.NO_PROBE, Verdict.NOT_APPLICABLE, optional=True)]) is (
        Outcome.PASS
    )


def test_text_output_states_the_result(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "noprobe.toml"
    config.write_text(f'[[tool]]\nname = "pay_invoice"\n{PAY}')
    assert main(["check", "--stdio", world(tmp_path), "--config", str(config)]) == 3
    out = capsys.readouterr().out
    assert "result: inconclusive" in out and "no evidence from: pay_invoice" in out
