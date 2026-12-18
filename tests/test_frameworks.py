"""T032: the fault proxy and the framework report (offline; local processes only)."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client

from oncecall import frameworks
from oncecall.frameworks import _free_port, _read_lines, _wait_port

ARGS = {"invoice_id": "inv-1", "amount_cents": 5, "currency": "EUR"}


async def _call_once(url: str) -> str:
    try:
        async with Client(url, read_timeout_seconds=1) as c:
            r = await c.call_tool("pay_invoice", ARGS)
            return "error" if r.is_error else "ok"
    except BaseException as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        return f"raised: {exc}"


def _run(tmp_path: Path, fault: str) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    wp, pp = _free_port(), _free_port()
    world = subprocess.Popen(
        [sys.executable, "-m", "oncecall.cli", "world", "--transport", "http",
         "--port", str(wp), "--truth", str(tmp_path / "truth.jsonl")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    proxy = subprocess.Popen(
        [sys.executable, "-m", "oncecall.faults.http_proxy", "--upstream",
         f"http://127.0.0.1:{wp}", "--port", str(pp), "--fault", fault, "--delay", "2",
         "--log", str(tmp_path / "calls.jsonl")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        _wait_port(wp)
        _wait_port(pp)
        seen = anyio.run(_call_once, f"http://127.0.0.1:{pp}/mcp")
    finally:
        for p in (proxy, world):
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
    return seen, _read_lines(tmp_path / "calls.jsonl"), _read_lines(tmp_path / "truth.jsonl")


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("none", "ok"),
        ("timeout_after_commit", "timed out"),
        ("lost_response", "stream ended"),
        ("error_after_commit", "error response"),
    ],
)
def test_proxy_fault_happens_after_the_effect(tmp_path: Path, fault: str, expected: str) -> None:
    seen, calls, effects = _run(tmp_path, fault)
    assert expected in seen
    tool_calls = [c for c in calls if "tools/call" in c["methods"]]
    assert len(tool_calls) == 1 and tool_calls[0]["tool"] == "pay_invoice"
    assert len(effects) == 1  # the payment happened although the caller saw a failure
    assert (tool_calls[0]["fault"] is None) == (fault == "none")


def test_config_names_existing_drivers_and_pins_versions() -> None:
    cfg = frameworks.load_config()
    assert cfg["faults"] and cfg["exclude_newer"]
    for fw in cfg["framework"]:
        assert (frameworks.CONFIG.parent / fw["driver"]).exists(), fw["name"]
        assert all("==" in p for p in fw["packages"]), fw["name"]
        assert "default" in fw["options"]


def test_report_counts_repeats_and_lists_their_reproduction() -> None:
    row = {
        "framework": "fw", "packages": ["fw==1"], "option": "default",
        "option_settings": {}, "fault": "lost_response", "calls_arrived": 1,
        "effects": 1, "outcome": "raised", "seen_by_model": "x|y",
    }  # fmt: skip
    data = {
        "round": "t",
        "date": "2026-12-16",
        "exclude_newer": "2026-12-16",
        "rows": [row, {**row, "option": "retry", "calls_arrived": 2, "effects": 2}],
    }
    md = frameworks.render_markdown(data)
    assert "Summary: 2 cases; the payment happened more than once in 1." in md
    assert "--framework fw --option retry --fault lost_response" in md
    assert "x/y" in md


def test_stored_round_matches_the_committed_report() -> None:
    stored = frameworks.RESULTS / "frameworks1.json"
    if not stored.exists():
        pytest.skip("no stored round yet")
    assert frameworks.report_text() == frameworks.REPORT.read_text(encoding="utf-8")


def test_round2_plan_follows_the_preregistration() -> None:
    """T190: every framework runs its round 1 set; the added fault only where declared;
    an older set keeps four candidates in order; mcp-python-client has none."""
    plan = frameworks.round2_plan()
    cfg = frameworks.load_config()
    names = [fw["name"] for fw in cfg["framework"]]
    assert [e["name"] for e in plan if e["set"] == "round1"] == names
    for e in plan:
        extra = e["name"] in {"langgraph", "langchain-mcp"}
        assert ("error_after_return" in e["faults"]) == extra, e["name"]
        assert e["faults"][:3] == cfg["faults"]
        if e["set"] == "older":
            assert len(e["candidates"]) == 4 and e["packages"] == e["candidates"][0]
    assert not [e for e in plan if e["name"] == "mcp-python-client" and e["set"] == "older"]
    text = (frameworks.CONFIG.parent / "ROUND2.md").read_text(encoding="utf-8")
    cfg2 = tomllib.loads(frameworks.CONFIG2.read_text(encoding="utf-8"))
    assert f"`exclude_newer` for this round: `{cfg2['exclude_newer']}`" in text
    for e in plan:
        if e["set"] != "round1":
            version = e["packages"][0].split("==")[1]
            assert version in text, (e["name"], e["set"], version)


def test_package_name_strips_extras_and_pins() -> None:
    assert frameworks.package_name("langchain[mcp]==1.7.0") == "langchain"
    assert frameworks.package_name("langchain-core") == "langchain-core"


def _r2row(fw: str, set_name: str, calls: int, effects: int, fault: str = "lost_response") -> dict:
    return {
        "framework": fw, "set": set_name, "option": "default", "fault": fault,
        "calls_arrived": calls, "effects": effects, "packages": [f"{fw}==1.0"],
        "resolved": {fw: "1.0"}, "outcome": "completed", "seen_by_model": "ok",
    }  # fmt: skip


def test_a_difference_is_a_pair_with_other_counts() -> None:
    rows = [_r2row("fw", "round1", 1, 1), _r2row("fw", "older", 2, 2), _r2row("fw", "newest", 1, 1)]
    pairs = frameworks.differences(rows)
    assert [(a["set"], b["set"]) for a, b in pairs] == [("round1", "older"), ("older", "newest")]
    assert frameworks.differences([_r2row("fw", "round1", 1, 1), _r2row("fw", "older", 1, 1)]) == []


def test_round2_section_reports_counted_differences_and_variation() -> None:
    round1 = {"rows": [_r2row("fw", "round1", 2, 2)]}
    data = {
        "round": "frameworks2", "date": "2026-12-17", "exclude_newer": "2026-12-17T14:45:00Z",
        "rows": [_r2row("fw", "round1", 1, 1), _r2row("fw", "older", 2, 2)],
        "differences": [{"framework": "fw", "option": "default", "fault": "lost_response",
                         "sets": ["round1", "older"], "counted": True}],
        "probes": {"fw|older": [{"packages": ["fw==1.0"], "calls": 1, "outcome": "completed"}]},
        "no_older": {"other": "no release"},
    }  # fmt: skip
    md = frameworks.render_round2(data, round1)
    assert "## Round 2: what changed between versions" in md
    assert "2 cases" in md and "after running both rows again, 1 counted" in md
    assert "(run-to-run variation): 1." in md
    assert "| other | older | none | no release |" in md
    assert "| fw | `default` | lost_response | round1 / older | yes |" in md


def test_normalise_removes_the_machine_path_to_the_drivers() -> None:
    seen = 'File "/tmp/x/tree/audit/frameworks/drivers/langchain_mcp_driver.py", line 3'
    assert (
        frameworks.normalise(seen)
        == 'File "audit/frameworks/drivers/langchain_mcp_driver.py", line 3'
    )
