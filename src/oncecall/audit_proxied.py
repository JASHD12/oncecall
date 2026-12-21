"""The audited cases with ``oncecall proxy`` in front (T207); the plan, written before
the first run, is ``audit/PROXY_ROUND.md``.

    oncecall audit --proxied      # audit/results/proxied1.json
"""

from __future__ import annotations

from typing import Any

import mcp_types as types
from mcp import Client

from oncecall.check.mcp_check import ClientFactory, Pause, ToolCase, Verdict, checked_round
from oncecall.core.store import MemoryStore
from oncecall.proxy.config import parse
from oncecall.proxy.server import META, Proxy, build_server
from oncecall.proxy.upstream import Upstream

#: The two situations of the plan, as the stored round names them.
AGENT, PROXY = "lost_before_agent", "lost_before_proxy"


class LosesOneReply(Upstream):
    """When armed, the server acts on the next call and its reply does not arrive."""

    armed = False

    async def call(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        lose, self.armed = self.armed, False
        result = await super().call(name, arguments)
        if lose:
            raise TimeoutError("the reply was lost")
        return result


async def run_cases(
    make_client: ClientFactory, cases: list[ToolCase], pause: Pause | None = None
) -> list[dict[str, Any]]:
    """Both situations for every case. Setup and probes go to the server directly."""
    pause = pause or Pause()
    upstream = LosesOneReply(make_client)
    cfg = parse({"tool": {name: {"offers": "neither"} for name in {c.name for c in cases}}})
    rows = []
    async with upstream.started():
        for case in cases:
            row: dict[str, Any] = {"tool": case.name, "case": case.label or case.name, "notes": []}
            for situation in (AGENT, PROXY):
                # A new store each time: a case without {tag} sends the same call in both.
                server = build_server(Proxy(cfg, upstream, MemoryStore()))
                said: list[str] = []

                async def through(
                    name: str,
                    arguments: dict[str, Any],
                    lose: bool = situation == PROXY,
                    server: Any = server,
                    said: list[str] = said,
                ) -> types.CallToolResult:
                    upstream.armed = lose and not said  # only the first of the two calls
                    async with Client(server) as agent:
                        result = await agent.call_tool(name, arguments)
                    said.append(str((result.meta or {}).get(META)))
                    return result

                notes: list[str] = []
                verdict = await checked_round(upstream.call, case, None, notes, pause, through)
                if verdict not in (Verdict.SAFE, Verdict.REPEATS):  # else they repeat ``said``
                    row["notes"] += [f"{situation}: {n}" for n in notes]
                row[situation] = {"verdict": verdict.value, "said": said}
            rows.append(row)
    return rows


def compare(audited: dict[str, Any], proxied: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per audited case: the verdict without the proxy, and both situations."""
    with_proxy = {(t["target"], r["case"]): r for t in proxied["targets"] for r in t["tools"]}
    return [
        {
            "target": t["target"],
            "case": r["case"],
            "direct": r["keyless_retry"],
            **{s: with_proxy.get((t["target"], r["case"]), {}).get(s) for s in (AGENT, PROXY)},
        }
        for t in audited["targets"]
        for r in t["tools"]
    ]


def counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    """The figures of the plan's "What counts"; never typed in."""
    repeated = [r for r in rows if r["direct"] == "repeats"]
    seen = [(r, r[s]) for r in rows for s in (AGENT, PROXY) if r[s]]

    def verdicts(situation: str, verdict: str) -> int:
        return sum(1 for r in repeated if r[situation] and r[situation]["verdict"] == verdict)

    return {
        "cases": len(rows),
        "repeated": len(repeated),
        "stopped_agent": verdicts(AGENT, "safe"),
        "stopped_proxy": verdicts(PROXY, "safe"),
        "still_repeats": sum(1 for _, s in seen if s["verdict"] == "repeats"),
        "false_success": sum(
            1
            for r, s in seen
            if s["verdict"] == "no_effect"
            and r["direct"] in ("safe", "repeats")
            and {"executed", "replayed"} & set(s["said"])
        ),
        "no_evidence": 2 * len(rows) - sum(s["verdict"] in ("safe", "repeats") for _, s in seen),
    }


def render(audited: dict[str, Any], proxied: dict[str, Any]) -> list[str]:
    """The section of docs/AUDIT.md about this round."""
    rows = compare(audited, proxied)
    c = counts(rows)

    def cell(s: dict[str, Any] | None) -> str:
        return f"{s['verdict']} ({', '.join(s['said'])})" if s else "not run"

    lines = [
        "## With the oncecall proxy in front",
        "",
        f"Round `{proxied['round']}`, run on {proxied['date']} by the same workflow; plan and",
        "limits, written before the run: `audit/PROXY_ROUND.md`. The same cases, with the",
        "proxy's default settings and nothing tuned per server.",
        "",
        f"Of the {c['repeated']} cases that repeated without the proxy, {c['stopped_agent']} did",
        f"not repeat when the reply was lost before the agent, and {c['stopped_proxy']} when it",
        f"was lost before the proxy. Repeats left: {c['still_repeats']}. Successes reported",
        f"without an effect: {c['false_success']}. Rounds without evidence, of all"
        f" {c['cases']} cases twice: {c['no_evidence']}.",
        "",
        "In brackets: what the proxy told the agent for the first and the second call.",
        "`held` means that a person has to check. A second identical call on purpose is also",
        "treated as a retry; only a business key or a different argument tells them apart.",
        "",
        "| server | case | without the proxy | reply lost before the agent "
        "| reply lost before the proxy |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['target']} | `{r['case']}` | {r['direct']} | {cell(r[AGENT])} "
            f"| {cell(r[PROXY])} |"
        )
    return lines
