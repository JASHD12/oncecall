"""The results as a dataset: JSON-lines files per configuration and a data card, ready
for a dataset repository on the Hugging Face Hub (T130; upload in T131).

    uv run oncecall dataset build --out ../oncecall-dataset

Every row comes from a committed result file; nothing is computed that the site does
not compute (``oncecall.site``). Libraries stay anonymous while their 14 days run
(``audit/disclosure.toml``), and the build refuses to write if a blocked name appears
anywhere in what it would publish (the same scan as ``scripts/publish_check.py``).
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from oncecall import site
from oncecall.bench.explore import episodes

ROOT = site.ROOT
EPISODES = "bench/results/2026-12-16/episodes.tar.gz"

#: config name -> (what one row is, its columns)
CONFIGS: dict[str, tuple[str, dict[str, str]]] = {
    "audit": (
        "one write tool of one public MCP server, made to lose a response and retried",
        {
            "server": "package name",
            "version": "package version tested",
            "ecosystem": "pypi or npm",
            "tool": "tool name",
            "case": "the check's case name",
            "keyless_retry": "safe, repeats, not_checked or error: a retry with no key",
            "same_key_retry": "the same with the same idempotency key",
            "hints": "the tool's declared MCP annotations",
            "hint_false": "true if a declared hint was contradicted",
            "class": "the audit's classification (docs/AUDIT.md)",
        },
    ),
    "frameworks": (
        "one agent framework or client, one option, one delivery fault",
        {
            "framework": "framework or client",
            "option": "retry setting tested",
            "fault": "delivery fault injected",
            "effects": "side effects counted at the service",
            "outcome": "what the caller saw",
            "calls_arrived": "tool calls that reached the server",
            "same_request_id": "whether a retry reused the JSON-RPC id",
        },
    ),
    "libraries": (
        "one protection library, one setting, one case",
        {
            "library": "library (a letter while its 14 days run)",
            "setting": "setting tested",
            "case": "failure case",
            "effects": "side effects counted",
            "verdict": "the case's verdict (docs/LIBRARIES.md)",
        },
    ),
    "replication_episodes": (
        "one IdempotencyBench episode run with a real model (round 1)",
        {
            "episode": "model__adapter__failure__condition__task_id",
            "model": "model id",
            "adapter": "agent framework adapter",
            "failure": "injected failure",
            "condition": "protection condition",
            "task_id": "benchmark task",
            "template": "task family",
            "success": "benchmark success",
            "ivr": "share of intended effects that were repeated",
            "violations": "repeated effects",
            "input_tokens": "model input tokens",
            "output_tokens": "model output tokens",
            "usd": "model cost in US dollars",
            "error": "why the episode was not scored, else null",
        },
    ),
    "replication_calls": (
        "one tool call made by the model in a stored round-1 episode",
        {
            "episode": "episode, as in replication_episodes",
            "index": "position in the episode",
            "tool": "tool called",
            "args": "arguments as sent (JSON)",
            "idempotency_key": "key the adapter or model sent, if any",
            "result": "what the tool returned (shortened to 300 characters)",
        },
    ),
}


def _audit() -> list[dict[str, Any]]:
    from oncecall import audit

    data = site._load(site.SOURCES["audit"])
    return [
        {
            "server": t["package"],
            "version": t["version"],
            "ecosystem": t["ecosystem"],
            "tool": r["tool"],
            "case": r.get("case", r["tool"]),
            "keyless_retry": r.get("keyless_retry"),
            "same_key_retry": r.get("same_key_retry"),
            "hints": r.get("hints") or {},
            "hint_false": bool(r.get("hint_false")),
            "class": audit.classify(r),
        }
        for t in data["targets"]
        for r in t["tools"] or []
    ]


def _frameworks() -> list[dict[str, Any]]:
    cols = CONFIGS["frameworks"][1]
    return [{k: r.get(k) for k in cols} for r in site._load(site.SOURCES["frameworks"])["rows"]]


def _libraries(name_libraries: bool) -> list[dict[str, Any]]:
    # Exactly the site's rows: names as letters while blocked, no free-text notes.
    return list(site.build(name_libraries)["libraries"]["rows"])


def _episodes() -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for line in (ROOT / site.REPLICATION).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        key = "__".join(r[k] for k in ("model", "adapter", "failure", "condition", "task_id"))
        rows[key] = r  # the last row of a rerun wins, as in site.replication()
    cols = CONFIGS["replication_episodes"][1]
    return [
        {"episode": k, **{c: r.get(c) for c in cols if c != "episode"}} for k, r in rows.items()
    ]


def _calls() -> list[dict[str, Any]]:
    out = []
    for name, r in episodes(ROOT / EPISODES):
        for i, c in enumerate(r.get("tool_calls") or []):
            out.append(
                {
                    "episode": name,
                    "index": i,
                    "tool": c.get("tool"),
                    "args": json.dumps(c.get("args") or {}, sort_keys=True),
                    "idempotency_key": c.get("idempotency_key"),
                    "result": str(c.get("result"))[:300],
                }
            )
    return out


def rows(name_libraries: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Every configuration's rows, from the committed results."""
    return {
        "audit": _audit(),
        "frameworks": _frameworks(),
        "libraries": _libraries(name_libraries),
        "replication_episodes": _episodes(),
        "replication_calls": _calls(),
    }


def _citation() -> tuple[str, str]:
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    title = next(ln.split(":", 1)[1].strip().strip('"') for ln in text.splitlines()
                 if ln.startswith("title:"))  # fmt: skip
    return title, site.project()["repository"]


def card(counts: dict[str, int], today: dt.date) -> str:
    """The dataset card (README.md with the Hub's YAML front matter)."""
    title, repo = _citation()
    yaml = ["---", "license: cc-by-4.0", "pretty_name: oncecall results", "tags:",
            "- agents", "- mcp", "- tool-use", "- idempotency", "configs:"]  # fmt: skip
    for i, name in enumerate(CONFIGS):
        yaml += [f"- config_name: {name}", f"  data_files: {name}.jsonl"]
        if i == 0:
            yaml.append("  default: true")
    yaml.append("---")
    body = [
        "",
        "# oncecall results",
        "",
        "> Research project. Every service called was simulated, or a public MCP server "
        "package run locally in a throwaway environment; no real payment, order or message "
        "was made. Nothing here is advice.",
        "",
        f"From the repository {repo} ({title}). Built on {today.isoformat()} by "
        "`oncecall dataset build` from the committed result files; every number on the "
        "project's site and README is computed from the same files.",
        "",
        "## Configurations",
        "",
    ]
    for name, (what, cols) in CONFIGS.items():
        body += [f"### `{name}` ({counts[name]} rows)", "", f"One row is {what}.", "",
                 "| column | meaning |", "|---|---|"]  # fmt: skip
        body += [f"| `{c}` | {m} |" for c, m in cols.items()]
        body.append("")
    body += [
        "## Method and limits",
        "",
        "- Audit, frameworks and libraries: a lost response is simulated between the "
        "caller and the server, and side effects are counted at the server (docs/AUDIT.md, "
        "docs/FRAMEWORKS.md, docs/LIBRARIES.md in the repository).",
        "- Replication: IdempotencyBench tasks run with one small model; the analysis was "
        "pre-registered (bench/PREREGISTRATION.md). One model and one run per cell: the "
        "numbers describe this run, not models in general.",
        "- Libraries with open reports are named by letter until 14 days after their "
        "maintainers were told.",
        "",
        "## Credit and licence",
        "",
        "Results and traces: CC BY 4.0; cite the repository and the date. The replication "
        "uses IdempotencyBench (MIT licence) tasks and scoring. Code: MIT, in the "
        "repository.",
        "",
    ]
    return "\n".join(yaml + body)


def _publish_check() -> Any:
    path = ROOT / "scripts" / "publish_check.py"
    spec = importlib.util.spec_from_file_location("publish_check", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publish_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def _jsonl(items: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in items)


def build(out: Path, today: dt.date, name_libraries: bool = False) -> list[str]:
    """Write the dataset into ``out``; return the problems (nothing written if any)."""
    data = rows(name_libraries)
    counts = {k: len(v) for k, v in data.items()}
    files = {f"{k}.jsonl": _jsonl(v) for k, v in data.items()}
    files["README.md"] = card(counts, today)
    pc = _publish_check()
    names = pc.blocked_names(pc.load_projects(ROOT), today)
    problems = [str(p) for rel, text in files.items() for p in pc.scan_text(rel, text, names)]
    if problems:
        return problems
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for rel, text in files.items():
        (out / rel).write_text(text, encoding="utf-8")
    return []
