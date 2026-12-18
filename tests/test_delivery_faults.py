"""T022: delivery faults in the proxy and in ``oncecall check`` (local processes only)."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import anyio
import pytest
from mcp import Client

from oncecall.check.mcp_check import ToolCase, Verdict, check_tools
from oncecall.faults import http_proxy
from oncecall.frameworks import _free_port, _read_lines, _wait_port

ARGS = {"invoice_id": "inv-1", "amount_cents": 5, "currency": "EUR"}


@contextmanager
def world(tmp_path: Path, mode: str = "keys") -> Iterator[str]:
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "oncecall.cli", "world", "--mode", mode, "--transport", "http",
         "--port", str(port), "--truth", str(tmp_path / "truth.jsonl")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        _wait_port(port)
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


async def _arm_call_release(base: str, fault: str) -> str:
    act = http_proxy.control(base)
    await act(f"arm:{fault}")
    async with Client(base + "/mcp", read_timeout_seconds=10) as c:
        try:
            r = await c.call_tool("pay_invoice", ARGS)
            seen = "error" if r.is_error else "ok"
        except Exception as exc:
            seen = f"raised {type(exc).__name__}"
    await act("release")
    return seen


@pytest.mark.parametrize(
    ("fault", "seen"), [("duplicate_delivery", "ok"), ("late_commit", "raised MCPError")]
)
def test_second_delivery_reaches_the_server(tmp_path: Path, fault: str, seen: str) -> None:
    with world(tmp_path) as up, http_proxy.running(up, tmp_path / "calls.jsonl") as base:
        got = anyio.run(_arm_call_release, base, fault)
    assert got == seen
    calls = [c for c in _read_lines(tmp_path / "calls.jsonl") if "tools/call" in c["methods"]]
    assert [c["fault"] for c in calls] == [fault, f"{fault}:second"]
    assert calls[0]["ids"] == calls[1]["ids"]  # the same request, not a client retry
    assert len(_read_lines(tmp_path / "truth.jsonl")) == 2 - (fault == "late_commit")


def test_held_request_is_released_by_itself_when_set_on_the_command_line(
    tmp_path: Path,
) -> None:
    async def once(url: str) -> None:
        async with Client(url, read_timeout_seconds=5) as c:
            await c.call_tool("pay_invoice", ARGS)
            await anyio.sleep(3)  # the proxy releases the duplicate after its 1 s delay

    with world(tmp_path) as up:
        port = _free_port()
        proc = subprocess.Popen(
            [sys.executable, "-m", "oncecall.faults.http_proxy", "--upstream", up,
             "--port", str(port), "--fault", "duplicate_delivery", "--delay", "1",
             "--log", str(tmp_path / "calls.jsonl")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            _wait_port(port)
            anyio.run(once, f"http://127.0.0.1:{port}/mcp")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    assert len(_read_lines(tmp_path / "truth.jsonl")) == 2


CASE = ToolCase(
    name="pay_invoice",
    arguments={"invoice_id": "inv-{tag}", "amount_cents": 100, "currency": "EUR"},
    key_argument="idempotency_key",
    probe={"tool": "lookup", "arguments": {"tool": "pay_invoice", "reference": "inv-{tag}"}},
)


def test_check_reports_delivery_fault_rounds(tmp_path: Path) -> None:
    faults = ("duplicate_delivery", "late_commit")
    with world(tmp_path) as up, http_proxy.running(up, tmp_path / "calls.jsonl") as base:
        reports = anyio.run(
            check_tools,
            lambda: Client(up + "/mcp", read_timeout_seconds=10),
            [CASE],
            faults,
            lambda: Client(base + "/mcp", read_timeout_seconds=10),
            http_proxy.control(base),
        )
    (r,) = reports
    assert r.fault_rounds == {
        "duplicate_delivery": Verdict.REPEATS,
        "duplicate_delivery, same key": Verdict.SAFE,
        "late_commit": Verdict.REPEATS,
        "late_commit, same key": Verdict.SAFE,
    }
    assert not r.problem
    assert r.to_dict()["fault_rounds"]["late_commit"] == "repeats"


def test_a_key_that_fails_under_late_commit_is_a_problem(tmp_path: Path) -> None:
    """A service without keys ignores the key: the late original pays again."""
    with (
        world(tmp_path, "lookup_only") as up,
        http_proxy.running(up, tmp_path / "calls.jsonl") as base,
    ):
        (r,) = anyio.run(
            check_tools,
            lambda: Client(up + "/mcp", read_timeout_seconds=10),
            [CASE],
            ("late_commit",),
            lambda: Client(base + "/mcp", read_timeout_seconds=10),
            http_proxy.control(base),
        )
    assert r.fault_rounds["late_commit, same key"] is Verdict.REPEATS
    assert r.problem


def test_delivery_faults_need_a_proxy() -> None:
    with pytest.raises(ValueError, match="proxied client"):
        anyio.run(check_tools, lambda: Client("http://127.0.0.1:1/mcp"), [CASE], ("late_commit",))
