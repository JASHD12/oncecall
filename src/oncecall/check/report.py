"""A shareable report of one `oncecall check` run: JSON, Markdown or a self-contained HTML file.

The report holds what the run measured and nothing else: the table of verdicts, what each
verdict means, the arguments used (secret-looking values masked), the command that
reproduces it, the oncecall version and the date. The caller passes the target and the
command already redacted (`oncecall.check.redact`). The JSON follows
`oncecall/check/schema/check-report-1.json` (``schema_version``).
"""

from __future__ import annotations

import datetime as dt
import html
import importlib.metadata
import json
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from oncecall.check.mcp_check import Outcome, ToolReport, Verdict

PRESETS = ("payments", "orders", "email")
SCHEMA_VERSION = "1"

NOTICE = (
    "oncecall is a research project. This report shows what one run of oncecall check "
    "observed against the server named below; it is not a certification and not advice."
)

MEANING = {
    Verdict.SAFE.value: "the retry left the state as the first call left it",
    Verdict.REPEATS.value: "the retry changed the state again: the effect happened twice",
    Verdict.NO_EFFECT.value: "the first call changed nothing (arguments or probe wrong)",
    Verdict.NO_PROBE.value: "no probe is configured, so nothing was observed",
    Verdict.NOT_APPLICABLE.value: "the round does not apply (e.g. the tool takes no key)",
    Verdict.NOT_CHECKED.value: "no probe, or the round does not apply (results before 0.1)",
    Verdict.ERROR.value: "the call or the probe failed",
}

RESULT_MEANING = {
    Outcome.PASS.value: "every required round gave evidence and no claim of safety was disproved",
    Outcome.FAIL.value: "a claim of safety was disproved, or a retry with the same key repeated",
    Outcome.INCONCLUSIVE.value: "a required round gave no evidence: it shows nothing either way",
    Outcome.ERROR.value: "the run could not execute (invalid config, or the server failed)",
}


def schema() -> dict[str, Any]:
    """The JSON Schema of :func:`document` (version :data:`SCHEMA_VERSION`)."""
    path = resources.files("oncecall.check") / "schema" / f"check-report-{SCHEMA_VERSION}.json"
    return dict(json.loads(path.read_text(encoding="utf-8")))


def document(
    reports: Sequence[ToolReport],
    *,
    target: str,
    command: str,
    result: Outcome,
    arguments: dict[str, Any] | None = None,
    error: str | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """The run as JSON (``--json`` and ``--report x.json``)."""
    args = arguments or {}
    return {
        "schema_version": SCHEMA_VERSION,
        **summary(reports, result),
        **({"error": error} if error else {}),
        "target": target,
        "command": command,
        "oncecall": version(),
        "date": (today or dt.date.today()).isoformat(),
        "reports": [{**r.to_dict(), "arguments": args.get(r.label or r.name, {})} for r in reports],
    }


def preset_path(name: str) -> Path:
    """The built-in config for one of the simulated services."""
    if name not in PRESETS:
        raise ValueError(f"preset must be one of {', '.join(PRESETS)}")
    return Path(str(resources.files("oncecall.check") / "presets" / f"{name}.toml"))


def version() -> str:
    try:
        return importlib.metadata.version("oncecall-mcp")
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover - source checkout
        return "unknown"


def rows(reports: Sequence[ToolReport]) -> list[dict[str, str]]:
    """One row per tool and round, in the order of the table printed by the CLI."""
    out = []
    for r in reports:
        name = r.label or r.name
        out.append({"tool": name, "round": "retry, no key", "verdict": r.keyless_retry.value})
        out.append({"tool": name, "round": "retry, same key", "verdict": r.same_key_retry.value})
        for round_name, v in r.fault_rounds.items():
            out.append({"tool": name, "round": round_name, "verdict": v.value})
        if r.hint_false:
            out.append({"tool": name, "round": "declared hints", "verdict": "false"})
    return out


def summary(reports: Sequence[ToolReport], result: Outcome) -> dict[str, Any]:
    """The run in numbers: its outcome, tools, rounds, repeats and rounds without evidence."""
    table = rows(reports)
    return {
        "result": result.value,
        "tools": len(reports),
        "rounds": sum(1 for row in table if row["round"] != "declared hints"),
        "repeats": sum(1 for row in table if row["verdict"] == "repeats"),
        "no_evidence": [m for r in reports for m in r.missing_evidence()],
    }


def render(
    reports: Sequence[ToolReport],
    *,
    target: str,
    command: str,
    result: Outcome,
    fmt: str = "md",
    today: dt.date | None = None,
    error: str | None = None,
    arguments: dict[str, Any] | None = None,
) -> str:
    """The report as Markdown (``fmt="md"``), HTML (``fmt="html"``) or JSON (``"json"``)."""
    if fmt == "json":
        doc = document(reports, target=target, command=command, result=result,
                       arguments=arguments, error=error, today=today)  # fmt: skip
        return json.dumps(doc, indent=1) + "\n"
    date = (today or dt.date.today()).isoformat()
    used_args = [(k, json.dumps(v, sort_keys=True)) for k, v in (arguments or {}).items()]
    s = summary(reports, result)
    why = error or RESULT_MEANING[s["result"]]
    gaps = s["no_evidence"]
    table = rows(reports)
    used = sorted({row["verdict"] for row in table if row["verdict"] in MEANING})
    if fmt == "md":
        lines = [
            "# oncecall check report",
            "",
            f"> {NOTICE}",
            "",
            f"- Server: `{target}`",
            f"- Result: **{s['result']}** ({s['tools']} tools, {s['repeats']} rounds repeated):"
            f" {why}",
            *[f"  - no evidence: {g}" for g in gaps],
            f"- oncecall {version()}, {date}",
            f"- Reproduce: `{command}`",
            "",
            "| tool | round | verdict |",
            "|---|---|---|",
            *[f"| {r['tool']} | {r['round']} | {r['verdict']} |" for r in table],
            "",
            "What the verdicts mean:",
            "",
            *[f"- `{v}`: {MEANING[v]}" for v in used],
            "",
            *(["Arguments used (secret-looking values masked):", ""] if used_args else []),
            *[f"- `{name}`: `{a}`" for name, a in used_args],
            *([""] if used_args else []),
        ]
        return "\n".join(lines)
    if fmt != "html":
        raise ValueError("fmt must be md, html or json")
    e = html.escape
    body_rows = "".join(
        f"<tr><td>{e(r['tool'])}</td><td>{e(r['round'])}</td>"
        f"<td class='{e(r['verdict'])}'>{e(r['verdict'])}</td></tr>"
        for r in table
    )
    meanings = "".join(f"<li><code>{e(v)}</code>: {e(MEANING[v])}</li>" for v in used)
    gap_list = "".join(f"<li>no evidence: {e(g)}</li>" for g in gaps)
    arg_items = "".join(f"<li><code>{e(n)}</code>: <code>{e(a)}</code></li>" for n, a in used_args)
    arg_block = (
        f"<p>Arguments used (secret-looking values masked):</p><ul>{arg_items}</ul>"
        if used_args
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>oncecall check report</title>
<style>body{{font-family:system-ui,sans-serif;max-width:48rem;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.3rem .6rem}}
.repeats,.false,.fail{{color:#b91c1c;font-weight:600}}.safe,.pass{{color:#15803d}}
.inconclusive,.error{{color:#6b7280}}
.note{{background:#fffbeb;padding:.6rem}}</style></head><body>
<h1>oncecall check report</h1>
<p class="note">{e(NOTICE)}</p>
<ul><li>Server: <code>{e(target)}</code></li>
<li>Result: <b class="{e(s["result"])}">{e(s["result"])}</b> ({s["tools"]} tools,
{s["repeats"]} rounds repeated): {e(why)}<ul>{gap_list}</ul></li>
<li>oncecall {e(version())}, {e(date)}</li>
<li>Reproduce: <code>{e(command)}</code></li></ul>
<table><tr><th>tool</th><th>round</th><th>verdict</th></tr>{body_rows}</table>
<p>What the verdicts mean:</p><ul>{meanings}</ul>
{arg_block}
</body></html>
"""
