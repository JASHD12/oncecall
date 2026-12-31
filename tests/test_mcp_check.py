"""T020: `oncecall check` flags the unsafe service modes of the world and passes safe ones."""

from __future__ import annotations

import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client, types
from mcp.shared.exceptions import MCPError

from oncecall.check.mcp_check import (
    Pause,
    ToolCase,
    Verdict,
    check_tools,
    checked_round,
    load_config,
)
from oncecall.cli import main
from oncecall.world.mcp_server import make_world_server
from oncecall.world.services import ServiceMode

EXAMPLE = Path(__file__).resolve().parent.parent / "docs" / "examples" / "check-payments.toml"


def _check(mode: ServiceMode, claim: bool = False, cases: list[ToolCase] | None = None):
    server, _ = make_world_server("payments", mode, claim_idempotent=claim)
    return anyio.run(check_tools, lambda: Client(server), cases or load_config(EXAMPLE))[0]


def test_keys_mode_is_safe_with_the_same_key_but_not_without() -> None:
    r = _check(ServiceMode.KEYS)
    assert r.keyless_retry is Verdict.REPEATS
    assert r.same_key_retry is Verdict.SAFE
    assert not r.problem


def test_service_that_ignores_keys_is_flagged() -> None:
    # lookup_only accepts no key: the same-key round repeats the payment.
    r = _check(ServiceMode.LOOKUP_ONLY)
    assert r.keyless_retry is Verdict.REPEATS
    assert r.same_key_retry is Verdict.REPEATS
    assert r.problem


def test_false_idempotent_hint_is_flagged() -> None:
    r = _check(ServiceMode.KEYS, claim=True)
    assert r.hint_false
    assert r.problem


def test_truthful_unannotated_safety_is_not_flagged() -> None:
    r = _check(ServiceMode.KEYS, claim=False)
    assert not r.hint_false


def test_no_probe_and_no_key_are_told_apart() -> None:
    case = ToolCase("pay_invoice", {"invoice_id": "i", "amount_cents": 1, "currency": "EUR"})
    r = _check(ServiceMode.NO_KEYS, cases=[case])
    assert r.keyless_retry is Verdict.NO_PROBE
    assert r.same_key_retry is Verdict.NOT_APPLICABLE


def test_file_probe_over_stdio(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    truth = tmp_path / "truth.jsonl"
    config = tmp_path / "check.toml"
    config.write_text(
        '[[tool]]\nname = "pay_invoice"\n'
        'arguments = { invoice_id = "inv-9", amount_cents = 5, currency = "EUR" }\n'
        '[tool.probe]\nfile = "truth.jsonl"\n'
        'match = { tool = "pay_invoice", reference = "inv-9" }\n'
    )
    cmd = (
        f"{sys.executable} -m oncecall.cli world --service payments --mode no_keys --truth {truth}"
    )
    code = main(["check", "--stdio", cmd, "--config", str(config)])
    out = capsys.readouterr().out
    assert "repeats" in out
    assert code == 0  # a keyless repeat without a safety claim is expected, not a defect
    assert main(["check", "--stdio", cmd, "--config", str(config), "--strict"]) == 1


def test_failing_probe_is_an_error_not_a_crash() -> None:
    # no_keys offers no lookup tool, so the configured probe cannot run.
    r = _check(ServiceMode.NO_KEYS)
    assert r.keyless_retry is Verdict.ERROR
    assert any("probe" in n for n in r.notes)


class _FakeResult:
    def __init__(self, error: bool, text: str) -> None:
        self.is_error = error
        self.structured_content = None
        self.content = [type("C", (), {"text": text})()]


class _FakeClient:
    """Answers every call with an error, as a read tool does for a missing record."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def call_tool(self, name: str, args: dict) -> _FakeResult:  # type: ignore[type-arg]
        self.calls.append(name)
        return _FakeResult(True, "NOT_FOUND")


def test_probe_error_is_state_only_when_asked() -> None:
    from oncecall.check.mcp_check import ProbeError, _snapshot

    client = _FakeClient()
    state = anyio.run(_snapshot, client.call_tool, {"tool": "read", "error_is_state": True})
    assert state == {"error": "NOT_FOUND"}
    try:
        anyio.run(_snapshot, client.call_tool, {"tool": "read"})
    except ProbeError:
        pass
    else:
        raise AssertionError("a failing probe without error_is_state must raise")


def test_probe_waits_before_reading(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from oncecall.check import mcp_check

    slept: list[float] = []

    async def fake_sleep(s: float) -> None:
        slept.append(s)

    monkeypatch.setattr(mcp_check.anyio, "sleep", fake_sleep)
    anyio.run(
        mcp_check._snapshot,
        _FakeClient().call_tool,
        {"tool": "r", "error_is_state": True, "wait_seconds": 2},
    )
    assert slept == [2.0]


def test_setup_calls_run_before_each_round_and_label_names_the_case() -> None:
    probe = {"tool": "lookup", "arguments": {"tool": "pay_invoice", "reference": "pre-{tag}"}}
    case = ToolCase(
        "pay_invoice",
        {"invoice_id": "main-{tag}", "amount_cents": 1, "currency": "EUR"},
        probe,
        setup_calls=[
            {
                "tool": "pay_invoice",
                "arguments": {"invoice_id": "pre-{tag}", "amount_cents": 1, "currency": "EUR"},
            }
        ],
        label="pay after a setup payment",
    )
    r = _check(ServiceMode.LOOKUP_ONLY, cases=[case])
    # The setup payment exists before the round; the tested call pays another invoice,
    # so the probe of the setup invoice sees no change.
    assert r.keyless_retry is Verdict.NO_EFFECT
    assert r.to_dict()["case"] == "pay after a setup payment"


def test_failing_setup_call_is_an_error() -> None:
    case = ToolCase(
        "pay_invoice",
        {"invoice_id": "i-{tag}", "amount_cents": 1, "currency": "EUR"},
        {"tool": "lookup", "arguments": {"tool": "pay_invoice", "reference": "i-{tag}"}},
        setup_calls=[{"tool": "pay_invoice", "arguments": {"invoice_id": "x"}}],
    )
    r = _check(ServiceMode.LOOKUP_ONLY, cases=[case])
    assert r.keyless_retry is Verdict.ERROR
    assert any("setup call" in n for n in r.notes)


class _Refusing:
    """A read tool, and a write tool whose second call ends with a JSON-RPC error."""

    def __init__(self, code: int, repeats: bool = False, first_too: bool = False) -> None:
        self.code, self.repeats, self.first_too = code, repeats, first_too
        self.writes = self.effects = 0

    async def __call__(self, name: str, args: dict) -> _FakeResult:  # type: ignore[type-arg]
        if name == "read":
            return _FakeResult(False, str(self.effects))
        self.writes += 1
        if self.writes == 1 or self.repeats:
            self.effects += 1
        if self.writes > 1 or self.first_too:
            raise MCPError(self.code, "Not sent: this request did not execute")
        return _FakeResult(False, "paid")


def _refused(server: _Refusing) -> tuple[Verdict, list[str]]:
    notes: list[str] = []
    case = ToolCase("write", {"ref": "{tag}"}, {"tool": "read"})
    return anyio.run(checked_round, server, case, None, notes, Pause(0.0)), notes


def test_a_retry_refused_with_a_json_rpc_error_is_judged_by_the_probe() -> None:
    verdict, notes = _refused(_Refusing(types.INTERNAL_ERROR))
    assert verdict is Verdict.SAFE
    assert notes == ["retry returned an error: Not sent: this request did not execute"]
    # The refusal alone proves nothing: the effect may have happened again all the same.
    assert _refused(_Refusing(types.INTERNAL_ERROR, repeats=True))[0] is Verdict.REPEATS


@pytest.mark.parametrize(
    "server",
    [
        _Refusing(types.CONNECTION_CLOSED),
        _Refusing(types.REQUEST_TIMEOUT),
        _Refusing(types.INTERNAL_ERROR, first_too=True),
    ],
    ids=["connection closed", "time-out", "first call refused"],
)
def test_a_lost_server_or_a_refused_first_call_still_ends_the_run(server: _Refusing) -> None:
    with pytest.raises(MCPError):
        _refused(server)
