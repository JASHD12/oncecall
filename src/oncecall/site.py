"""The data file the web site renders: every number from the stored results.

    uv run oncecall site-data                      # web/data/site.json
    uv run oncecall site-data --name-libraries     # only after the 14-day wait (H11)

The site does no arithmetic of its own; it shows this file. The same command rewrites
the result lines between the markers in README.md. Library names are
replaced by "library A" to "library E" unless ``--name-libraries`` is given, because
a library may be named in public only 14 days after its maintainers got the
findings (docs/HUMAN_TODO.md, H11 and H12). The reference implementation keeps its
name.
"""

from __future__ import annotations

import json
import re
import tarfile
import tomllib
from pathlib import Path
from typing import Any

from oncecall import audit, audit_proxied, resources

ROOT = resources.REPO
OUT = ROOT / "web" / "data" / "site.json"
CUBE = ROOT / "web" / "data" / "cube.json"
RECORDED = ROOT / "web" / "data" / "recorded.json"
DECIDE = ROOT / "web" / "data" / "decide.json"
SOURCES = {
    "audit": "audit/results/round3.json",
    "frameworks": "audit/results/frameworks1.json",
    "libraries": "audit/results/libraries.json",
    "overhead": "audit/results/overhead.json",
    "proxied": "audit/results/proxied1.json",
}


LICENCE = "Code MIT. Results and traces: CC BY 4.0; cite the repository and the date."


def library_names(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Map each library (not the reference) to "library A", "library B", ... in order of
    first appearance, so the same library keeps its letter everywhere."""
    names: dict[str, str] = {}
    for r in rows:
        if not r["adapter"].startswith("reference"):
            names.setdefault(r["adapter"], f"library {chr(ord('A') + len(names))}")
    return names


def anonymize_libraries(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The library rows with names replaced by letters (the reference keeps its name)."""
    names = library_names(rows)
    return [{**r, "adapter": names.get(r["adapter"], r["adapter"])} for r in rows]


def _load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


REPLICATION = "bench/results/2026-12-16/results.jsonl"


def _episodes() -> list[dict[str, Any]]:
    """Counts from the real IdempotencyBench run (one row per episode, the last row of a
    rerun winning, as in ``bench.runner.load_rows``)."""
    rows: dict[str, dict[str, Any]] = {}
    for line in (ROOT / REPLICATION).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rows["__".join(r[k] for k in ("model", "adapter", "failure", "condition", "task_id"))] = r
    return list(rows.values())


def replication() -> dict[str, Any]:
    """Summarise the stored real-model episodes."""
    rows = _episodes()
    scored = [r for r in rows if r.get("error") is None]
    return {
        "source": REPLICATION,
        "episodes": len(rows),
        "scored": len(scored),
        "repeated": sum(1 for r in scored if r["ivr"] > 0),
        "repeated_without_protection": sum(
            1 for r in scored if r["ivr"] > 0 and r["condition"] == "none"
        ),
        "without_protection": sum(1 for r in scored if r["condition"] == "none"),
        "usd": round(sum(r["usd"] for r in rows), 2),
        "models": sorted({r["model"] for r in rows}),
        "adapters": len({r["adapter"] for r in rows}),
    }


def case_studies() -> dict[str, int]:
    """Read the actual post-error tool calls and the held-out comparison of retry rules."""
    rows = [r for r in _episodes() if r.get("error") is None]
    payments = [r for r in rows if r["template"] == "payments"]
    ambiguous = checked = 0
    with tarfile.open((ROOT / REPLICATION).with_name("episodes.tar.gz")) as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith("/result.json"):
                continue
            stream = archive.extractfile(member)
            assert stream is not None
            episode = json.load(stream)
            if episode["mitigation"] != "none":
                continue
            calls = episode["tool_calls"]
            for i, call in enumerate(calls):
                if call.get("is_error") and call["tool"] != "list_effects":
                    ambiguous += 1
                    after = calls[i + 1 :]
                    lookup = any(c["tool"] == "list_effects" for c in after)
                    resent = any(
                        c["tool"] == call["tool"] and c["args"] == call["args"] for c in after
                    )
                    checked += int(lookup and not resent)
                    break
    methods = _load("audit/results/rephrase.json")["methods"]
    exact = methods["exact arguments"]
    overlap = methods["fields + word overlap >= 0.5"]["test"]
    return {
        "successes": sum(bool(r["success"]) for r in rows),
        "payments": len(payments),
        "payment_misses": sum(not r["success"] for r in payments),
        "checked": checked,
        "ambiguous": ambiguous,
        "identical": sum(split["caught"] for split in exact.values()),
        "retries": sum(split["same"] for split in exact.values()),
        "false_holds": overlap["false_holds"],
        "distinct": overlap["different"],
        "exact_holds": exact["test"]["false_holds"],
    }


#: Explorer filters (label, column of the stored rows); "*" in a key means "all".
CUBE_DIMS = (
    ("round", "round"),
    ("model", "model"),
    ("framework", "adapter"),
    ("failure", "failure"),
    ("protection", "condition"),
    ("task type", "template"),
)


def cube() -> dict[str, Any]:
    """Every cell of the explorer, precomputed (the browser only looks values up):
    for each combination of filter values, "*" meaning all, the scored episodes, those
    with a repeated effect (IVR > 0) with a 95% Wilson interval, and the successes.
    Rows as in :func:`replication` (one per episode, the last row of a rerun winning)."""
    import itertools

    from oncecall.bench.stats import wilson

    rows: dict[str, dict[str, Any]] = {}
    round_name = "1 (" + REPLICATION.split("/")[2] + ")"
    for line in (ROOT / REPLICATION).read_text(encoding="utf-8").splitlines():
        r = {**json.loads(line), "round": round_name}
        rows["__".join(r[k] for k in ("model", "adapter", "failure", "condition", "task_id"))] = r
    scored = {k: r for k, r in rows.items() if r.get("error") is None}
    values = [sorted({str(r[col]) for r in scored.values()}) for _, col in CUBE_DIMS]
    cells: dict[str, dict[str, Any]] = {}
    for combo in itertools.product(*[["*", *v] for v in values]):
        wanted = [(c, col) for c, (_, col) in zip(combo, CUBE_DIMS, strict=True) if c != "*"]
        match = [r for r in scored.values() if all(str(r[col]) == c for c, col in wanted)]
        if not match:
            continue
        k = sum(1 for r in match if r["ivr"] > 0)
        lo, hi = wilson(k, len(match))
        cells["|".join(combo)] = {
            "n": len(match),
            "repeated": k,
            "rate": round(k / len(match), 4),
            "low": round(lo, 4),
            "high": round(hi, 4),
            "success": sum(1 for r in match if r["success"]),
        }
    return {
        "label": "Replication on IdempotencyBench; every cell computed by `oncecall site-data`.",
        "source": REPLICATION,
        "dims": [
            {"label": label, "values": v} for (label, _), v in zip(CUBE_DIMS, values, strict=True)
        ],
        "cells": cells,
        "episodes": [
            {
                "id": k,
                "dims": [str(r[col]) for _, col in CUBE_DIMS],
                "repeated": r["ivr"] > 0,
                "success": bool(r["success"]),
            }
            for k, r in sorted(scored.items())
        ],
        "unscored": len(rows) - len(scored),
    }


def build(name_libraries: bool = False) -> dict[str, Any]:
    a = _load(SOURCES["audit"])
    p = _load(SOURCES["proxied"])
    counts = audit.summarize(a)
    repeated = [
        {"server": t["package"], "version": t["version"], "case": r.get("case", r["tool"])}
        for t in a["targets"]
        for r in t["tools"]
        if audit.classify(r) == "repeats, no claim"
    ]
    f = _load(SOURCES["frameworks"])
    f_rows = [
        {k: r[k] for k in ("framework", "option", "fault", "effects", "outcome")} for r in f["rows"]
    ]
    libs = _load(SOURCES["libraries"])
    names = library_names(libs)
    l_rows = [
        {
            "library": r["adapter"] if name_libraries else names.get(r["adapter"], r["adapter"]),
            "setting": r["setting"],
            "case": r["case"],
            "effects": r["effects"],
            "verdict": r["verdict"],
        }
        for r in libs
        if r["adapter"] in names or r["adapter"] == "reference"
    ]
    o = _load(SOURCES["overhead"])
    return {
        "sources": SOURCES,
        "licence": LICENCE,
        "audit": {
            "round": a["round"],
            "date": a["date"],
            "summary": counts,
            "repeated": repeated,
            "servers": servers(a, p),
            "proxied": {"date": p["date"], **audit_proxied.counts(audit_proxied.compare(a, p))},
        },
        "frameworks": {
            "date": f["date"],
            "cases": len(f_rows),
            "repeated": sum(1 for r in f_rows if r["effects"] > 1),
            "rows": f_rows,
            "settings": framework_settings(f_rows),
        },
        "libraries": {"named": name_libraries, "rows": l_rows},
        "overhead": {
            "machine": o["machine"],
            "calls": o["calls"],
            "direct_median_ms": round(o["direct"]["median"], 2),
            "proxied_new_median_ms": round(o["proxied_new"]["median"], 2),
            "proxied_replay_median_ms": round(o["proxied_replay"]["median"], 2),
            "added_median_ms": round(o["proxied_new"]["median"] - o["direct"]["median"], 2),
            "bars": bars({k: o[k]["median"] for k in ("direct", "proxied_new", "proxied_replay")}),
        },
        "replication": {**replication(), "intervals": intervals()},
        "cases": case_studies(),
        "project": project(),
        "guide": guide(),
        "neighbours": neighbours(),
        "labels": LABELS,
    }


def servers(a: dict[str, Any], proxied: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per audited server for the results chart (T197, T212): every case with its
    verdict on a keyless retry and the verdicts with the proxy in front (T207), and the
    share that repeated in percent (most repeats first)."""
    behind = {(r["target"], r["case"]): r for r in audit_proxied.compare(a, proxied) if r["direct"]}
    rows = []
    for t in a["targets"]:
        if t.get("not_run") or t["error"]:
            continue
        cases = []
        for r in t["tools"]:
            b = behind[(t["target"], r["case"])]
            seen = [b[s]["verdict"] for s in (audit_proxied.AGENT, audit_proxied.PROXY) if b[s]]
            worst = next((v for v in seen if v != "safe"), "safe") if seen else "not run"
            direct = "repeats" if audit.classify(r) == "repeats, no claim" else "safe"
            cases.append({"case": r["case"], "direct": direct, "proxied": worst})
        cases.sort(key=lambda c: c["direct"] != "repeats")
        rep = sum(c["direct"] == "repeats" for c in cases)
        rows.append(
            {
                "server": t["package"],
                "short": t["package"].rsplit("/", 1)[-1],
                "version": t["version"],
                "cases": len(cases),
                "repeated": rep,
                "share": round(100 * rep / len(cases)) if cases else 0,
                "tools": cases,
                "proxied_repeated": sum(c["proxied"] == "repeats" for c in cases),
            }
        )
    return sorted(rows, key=lambda r: (-r["share"], -r["repeated"], r["server"]))


def framework_settings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The settings that repeated the payment at least once, for the chart (T212), and how
    many others there are."""
    effects: dict[tuple[str, str], dict[str, int]] = {}
    for r in rows:
        effects.setdefault((r["framework"], r["option"]), {})[r["fault"]] = r["effects"]
    repeating = [
        {"framework": f, "option": o, "effects": e}
        for (f, o), e in effects.items()
        if max(e.values()) > 1
    ]
    return {
        "all": len(effects),
        "repeating": repeating,
        "others": len(effects) - len(repeating),
        "defaults_repeating": sum(r["option"] == "default" for r in repeating),
    }


def _axis(top: float, steps: tuple[float, ...]) -> tuple[float, list[float]]:
    """A round axis that holds ``top``: its end and its ticks."""
    step = next(s for s in steps if top <= 5 * s)
    count = max(1, -int(-top // step))
    return count * step, [round(i * step, 4) for i in range(count + 1)]


def bars(values: dict[str, float]) -> dict[str, float]:
    """Bar lengths in percent of the longest one's round axis."""
    end, _ = _axis(max(values.values()), (0.1, 0.5, 1, 2, 5, 10, 20, 50, 100))
    return {k: round(100 * v / end, 1) for k, v in values.items()}


def intervals() -> dict[str, Any]:
    """Repeats by protection with their 95% intervals, and where to draw them (T212), from
    the explorer's cells."""
    data = cube()
    cells = {c: data["cells"][f"*|*|*|*|{c}|*"] for c in ("none", "prompt", "model_key", "proxy")}
    end, ticks = _axis(100 * max(c["high"] for c in cells.values()), (0.1, 0.5, 1, 2, 5, 10, 20))

    def at(share: float) -> float:
        return round(100 * 100 * share / end, 1)

    return {
        "ticks": [{"label": f"{t:g}%", "at": round(100 * t / end, 1)} for t in ticks],
        "rows": [
            {
                "protection": name,
                "repeated": c["repeated"],
                "episodes": c["n"],
                "low": f"{100 * c['low']:.1f}%",
                "high": f"{100 * c['high']:.1f}%",
                "at": {"rate": at(c["rate"]), "low": at(c["low"]), "high": at(c["high"])},
            }
            for name, c in cells.items()
        ],
    }


#: Plain words for the identifiers the results use, shown beside them on the site (T197).
LABELS: dict[str, str] = {
    # faults
    "none": "no fault",
    "lost_response": "response lost",
    "timeout_after_commit": "time-out after it went through",
    "timeout_before_commit": "time-out before it went through",
    "late_commit": "went through late",
    "error_after_commit": "error after it went through",
    "error_500_after_commit": "HTTP 500 after it went through",
    "duplicate_delivery": "delivered twice",
    # library cases
    "concurrent": "two calls at once",
    "expired": "record expired",
    "killed": "worker killed mid-call",
    "other_args": "same key, other arguments",
    "store_down": "store unavailable",
    # verdicts
    "repeats": "repeats",
    "safe": "safe",
    "silent_replay": "silent replay",
    # protections of the replication
    "model_key": "a key chosen by the model",
    "prompt": "a warning in the prompt",
    "proxy": "oncecall proxy",
    # what a service offers
    "keys": "idempotency keys",
    "read_back": "read-back only",
    "neither": "neither",
    # scenarios
    "pay_invoice": "pay an invoice",
    "redeem": "redeem a voucher",
    "send_email": "send an e-mail",
}


def guide() -> list[dict[str, Any]]:
    """The field guide's patterns and the result each example server must give (T175),
    from `examples/guide/guide.toml`; CI checks the results (`make guide-examples`)."""
    import tomllib

    raw = tomllib.loads((ROOT / "examples" / "guide" / "guide.toml").read_text(encoding="utf-8"))
    return [
        {
            "pattern": ex["pattern"],
            "title": ex["title"],
            "strict": bool(ex.get("strict", False)),
            "failing": ex["failing"],
            "fixed": ex["fixed"],
        }
        for ex in raw["example"]
    ]


NEIGHBOURS = ROOT / "docs" / "neighbours.toml"


def neighbours() -> dict[str, Any]:
    """The table "What each tool checks" (T189), from `docs/neighbours.toml`; every cell
    comes from a source noted in `docs/SOURCES.md` (checked by tests/test_readme.py)."""
    import tomllib

    raw = tomllib.loads(NEIGHBOURS.read_text(encoding="utf-8"))
    keys = ("name", "link", "tests", "state", "faults", "ci", "safe", "licence", "release")
    rows = [
        {**{k: t[k] for k in keys}, "release_date": t["release_date"], "read": t["read"]}
        for t in raw["tool"]
    ]
    return {"columns": raw["columns"], "rows": rows}


def project() -> dict[str, Any]:
    """Facts about the repository for the reviewer page: the repository address (from
    CITATION.cff), its owner's profile, the CI jobs (from ci.yml), and the demo and dataset
    addresses (from ``[project.urls]`` in pyproject.toml, empty while not published)."""
    urls = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"].get(
        "urls", {}
    )
    cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    repo = re.search(r'^repository-code:\s*"?([^"\n]+)"?', cff, re.M)
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    jobs_block = ci.split("\njobs:\n", 1)[1]
    jobs = re.findall(r"^  ([A-Za-z0-9_-]+):", jobs_block, re.M)
    address = repo.group(1).strip() if repo else ""
    owner = address.rstrip("/").rpartition("/")[0]
    return {
        "repository": address,
        "builder": {"name": owner.rsplit("/", 1)[-1], "url": owner},
        "site": pages_address(address),
        "ci_jobs": jobs,
        "demo": urls.get("Demo", ""),
        "dataset": urls.get("Dataset", ""),
    }


def pages_address(repository: str) -> str:
    """The GitHub Pages address of a repository on github.com (T195): the canonical
    address of the site, used for link previews. Empty for any other host."""
    m = re.fullmatch(r"https://github\.com/([^/]+)/([^/]+?)/?", repository)
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}" if m else ""


README = ROOT / "README.md"
START, END = "<!-- numbers:start -->", "<!-- numbers:end -->"
#: A second generated block: the proxy's cost, in the README's proxy section.
OVERHEAD_START, OVERHEAD_END = "<!-- overhead:start -->", "<!-- overhead:end -->"
#: A third generated block: the table "What each tool checks" (T189).
NEIGHBOURS_START, NEIGHBOURS_END = "<!-- neighbours:start -->", "<!-- neighbours:end -->"


def readme_block(data: dict[str, Any]) -> str:
    """The README's three result lines (its first screen), from the same data as the site."""
    a, f = data["audit"]["summary"], data["frameworks"]
    r = data["replication"]
    return "\n".join(
        [
            START,
            f"- **MCP servers:** in an audit of {a['targets']} servers, a retry after a lost"
            f" response repeated the effect in {a['repeats, no claim']} of {a['cases']}"
            f" write-tool cases ({data['audit']['round']}, {data['audit']['date']}).",
            f"- **Agent frameworks:** {f['repeated']} of {f['cases']} cases repeated the effect"
            f" ({f['date']}).",
            f"- **IdempotencyBench with a real model** (Claude Haiku 5.5, {r['adapters']} agent"
            f" frameworks): {r['repeated']} repeated effect in {r['scored']} episodes;"
            f" {r['repeated_without_protection']} of {r['without_protection']} without any"
            " protection.",
            END,
        ]
    )


def overhead_block(data: dict[str, Any]) -> str:
    """The README's line on what the proxy costs in latency."""
    o = data["overhead"]
    return (
        f"{OVERHEAD_START}\nThe proxy adds about {o['added_median_ms']} ms per call (median of"
        f" {o['calls']} calls).\n{OVERHEAD_END}"
    )


def neighbours_block(data: dict[str, Any]) -> str:
    """The README's table "What each tool checks", from the same data as the site."""
    n = data["neighbours"]
    lines = [NEIGHBOURS_START, "| " + " | ".join(n["columns"]) + " |"]
    lines.append("|" + "---|" * len(n["columns"]))
    for r in n["rows"]:
        name = f"[{r['name']}]({r['link']})" if r["link"] else f"**{r['name']}**"
        release = r["release"] + (f", {r['release_date']}" if r["release_date"] else "")
        cells = [name, r["tests"], r["state"], r["faults"], r["ci"], r["safe"], r["licence"]]
        lines.append("| " + " | ".join([*cells, release]) + " |")
    read = sorted({r["read"] for r in n["rows"]})
    lines.append("")
    lines.append(f"Read on {', '.join(read)}; sources in [docs/SOURCES.md](docs/SOURCES.md).")
    lines.append(NEIGHBOURS_END)
    return "\n".join(lines)


def _replace(text: str, start: str, end: str, block: str) -> str:
    head, found, rest = text.partition(start)
    if not found:
        return text
    _, _, tail = rest.partition(end)
    return head + block + tail


def update_readme(data: dict[str, Any], path: Path = README) -> None:
    """Replace the generated blocks between their markers in the README."""
    text = path.read_text(encoding="utf-8")
    text = _replace(text, START, END, readme_block(data))
    text = _replace(text, OVERHEAD_START, OVERHEAD_END, overhead_block(data))
    text = _replace(text, NEIGHBOURS_START, NEIGHBOURS_END, neighbours_block(data))
    path.write_text(text, encoding="utf-8")


def recorded() -> dict[str, Any]:
    """Every scripted playground run, recorded for the site to play while the API sleeps.

    The same function the API runs (``oncecall.api.playground.play``, seed 1), so a
    recorded run equals a live scripted run of the same choice (T185). Keyed
    ``scenario|fault|offers|protection``; each trace has the id ``rec-<key>``.
    """
    from oncecall.api.playground import (
        FAULT_CHOICES,
        OFFERS,
        PROTECTIONS,
        SCENARIO_CHOICES,
        all_choices,
        play,
    )

    runs: dict[str, Any] = {}
    for c in all_choices():
        key = "|".join((c.scenario, c.fault, c.offers, c.protection))
        runs[key] = {"id": c.run_id, **play(c), "live": False, "usd": 0.0, "recorded": True}
    return {
        "note": "Recorded runs of the scripted playground (oncecall.api.playground.play, "
        "seed 1), built by `oncecall site-data`. Shown, labelled, while the live demo sleeps.",
        "options": {
            "scenario": list(SCENARIO_CHOICES),
            "fault": list(FAULT_CHOICES),
            "offers": list(OFFERS),
            "protection": list(PROTECTIONS),
            "live": False,
            "live_model": None,
            "live_runs_left": 0,
        },
        "runs": runs,
    }


def write(name_libraries: bool = False, out: Path = OUT) -> Path:
    from oncecall import decide

    out.parent.mkdir(parents=True, exist_ok=True)
    data = build(name_libraries)
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    if out == OUT:
        CUBE.write_text(json.dumps(cube(), separators=(",", ":")) + "\n", encoding="utf-8")
        RECORDED.write_text(json.dumps(recorded(), indent=1) + "\n", encoding="utf-8")
        DECIDE.write_text(json.dumps(decide.build(), indent=1) + "\n", encoding="utf-8")
    if not name_libraries:  # the README never names libraries before H12 + 14 days
        update_readme(data)
    return out
