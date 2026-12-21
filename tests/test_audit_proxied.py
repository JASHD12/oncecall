"""T207: the runner that puts the proxy in front of the audited cases."""

from __future__ import annotations

from typing import Any

import anyio
from mcp import Client
from mcp.server import MCPServer

from oncecall import audit_proxied
from oncecall.audit_proxied import AGENT, PROXY
from oncecall.check.mcp_check import Pause, ToolCase, check_tools

RUN_SQL = "run_sql"


def database() -> tuple[MCPServer, list[str]]:
    """One tool that writes and reads, like the SQL tools of two audited servers."""
    rows: list[str] = []
    server = MCPServer("db")

    @server.tool()
    def run_sql(sql: str) -> list[str]:
        if sql.startswith("insert "):
            rows.append(sql.removeprefix("insert "))
            return ["ok"]
        return [r for r in rows if r == sql.removeprefix("select ")]

    @server.tool()
    def nothing(name: str) -> str:
        return "ok"

    return server, rows


INSERT = ToolCase(
    RUN_SQL,
    {"sql": "insert r-{tag}"},
    {"tool": RUN_SQL, "arguments": {"sql": "select r-{tag}"}},
    setup_calls=[{"tool": RUN_SQL, "arguments": {"sql": "insert setup"}}],
    label="INSERT",
)
IDLE = ToolCase("nothing", {"name": "{tag}"}, INSERT.probe)


def test_a_repeating_case_acts_once_in_both_situations() -> None:
    server, rows = database()
    direct = anyio.run(check_tools, lambda: Client(server), [INSERT])[0]
    assert direct.keyless_retry.value == "repeats"
    rows.clear()
    pause = Pause(minimum=0.0)
    got = anyio.run(audit_proxied.run_cases, lambda: Client(server), [INSERT, IDLE], pause)
    assert got[0][AGENT] == {"verdict": "safe", "said": ["executed", "replayed"]}
    assert got[0][PROXY] == {"verdict": "safe", "said": ["held", "held"]}
    # The setup call is made directly, once per situation, and is never swallowed.
    assert sorted(r[:2] for r in rows) == ["r-", "r-", "se", "se"]
    assert got[1][AGENT]["verdict"] == "no_effect"


def stored(*rows: tuple[str, str, dict[str, Any] | None]) -> tuple[dict[str, Any], dict[str, Any]]:
    audited = [{"case": c, "keyless_retry": direct} for c, direct, _ in rows]
    proxied = [{"case": c, **both} for c, _, both in rows if both]
    return (
        {"targets": [{"target": "t", "tools": audited}]},
        {"round": "p", "date": "d", "targets": [{"target": "t", "tools": proxied}]},
    )


def both(verdict: str, *said: str) -> dict[str, Any]:
    return {s: {"verdict": verdict, "said": list(said)} for s in (AGENT, PROXY)}


def test_the_figures_count_what_the_plan_says() -> None:
    audited, proxied = stored(
        ("stopped", "repeats", both("safe", "executed", "replayed")),
        ("failed", "repeats", both("repeats", "executed", "executed")),
        ("lied", "safe", both("no_effect", "executed", "replayed")),
        ("honest", "repeats", both("no_effect", "held", "held")),
        ("not run", "repeats", None),
    )
    c = audit_proxied.counts(audit_proxied.compare(audited, proxied))
    assert (c["cases"], c["repeated"], c["stopped_agent"], c["stopped_proxy"]) == (5, 4, 1, 1)
    assert (c["still_repeats"], c["false_success"], c["no_evidence"]) == (2, 2, 6)
    text = "\n".join(audit_proxied.render(audited, proxied))
    assert "| t | `not run` | repeats | not run | not run |" in text
    assert "safe (executed, replayed)" in text
