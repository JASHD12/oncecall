"""Helpers for server authors' own test suites.

    from oncecall.testing import assert_retry_safe

    def test_pay_invoice_is_retry_safe():
        assert_retry_safe(my_mcp_server, "oncecall.toml")

``target`` is anything the MCP ``Client`` accepts: an in-process server object, a
URL, or ``StdioServerParameters``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anyio
from mcp import Client

from oncecall.check.mcp_check import (
    ToolReport,
    Verdict,
    check_tools,
    format_reports,
    load_config,
)


def check(target: Any, config: str | Path, timeout: float = 30.0) -> list[ToolReport]:
    """Run ``oncecall check`` against ``target`` and return one report per tool."""
    cases = load_config(Path(config))
    return anyio.run(check_tools, lambda: Client(target, read_timeout_seconds=timeout), cases)


def assert_retry_safe(
    target: Any, config: str | Path, require_key: bool = True, strict: bool = False
) -> None:
    """Fail if a retry repeats an effect where it must not.

    Fails when a declared hint is false or a same-key retry repeats the effect, and when
    a required round gave no evidence (the run would be ``inconclusive``: a wrong probe
    must not pass a test). With ``require_key`` (default) a tool must also have been
    checked with a key and held. With ``strict`` a repeated keyless retry fails too.
    """
    reports = check(target, config)
    missing = [m for r in reports for m in r.missing_evidence()]
    if missing:
        raise AssertionError("no evidence (check the probe and arguments): " + "; ".join(missing))
    bad = [r for r in reports if r.problem]
    if require_key:
        bad += [r for r in reports if r.same_key_retry is not Verdict.SAFE and r not in bad]
    if strict:
        bad += [r for r in reports if r.keyless_retry is Verdict.REPEATS and r not in bad]
    if bad:
        raise AssertionError("retry repeats an effect:\n" + format_reports(bad))
