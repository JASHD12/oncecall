"""How audit targets are chosen: downloads in the last month, recorded with the date.

    uv run python -m oncecall.selection fetch --date 2026-12-16   # network; raw counts
    uv run python -m oncecall.selection render --date 2026-12-16  # audit/SELECTION.md

``fetch`` stores the raw counts in ``audit/selection/<date>.json``. ``render`` joins
them with the written decisions in ``audit/selection/review.toml`` and refuses to
write the page if an npm package at or above the cut has no decision, so no
package is passed over silently.
"""

from __future__ import annotations

import argparse
import json
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from oncecall.audit import ROOT, TARGETS

SELECTION = ROOT / "audit" / "selection"
NPM_QUERIES = ("keywords:mcp-server", "keywords:modelcontextprotocol", "mcp server")
USER_AGENT = "oncecall-audit-selection (research; contact via repository issues)"


def _get(url: str) -> Any:
    """GET JSON; waits and tries again on 429 and other failures (five attempts)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if attempt == 5 or exc.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(float(exc.headers.get("Retry-After") or 10 * attempt))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(5 * attempt)
    raise AssertionError("unreachable")


def _npm_downloads(name: str) -> int | None:
    try:
        url = f"https://api.npmjs.org/downloads/point/last-month/{name}"
        return int(_get(url)["downloads"])
    except Exception:  # a package without counts is left out, not guessed
        return None


def fetch(date: str) -> Path:
    """Downloads in the last month for the npm search pool and the PyPI list."""
    review = load_review()
    names: set[str] = set()
    for q in NPM_QUERIES:
        for start in (0, 250):
            query = urllib.parse.urlencode({"text": q, "size": 250, "from": start})
            data = _get(f"https://registry.npmjs.org/-/v1/search?{query}")
            names.update(o["package"]["name"] for o in data["objects"])
    ordered = sorted(names)
    npm: dict[str, int] = {}
    failed: list[str] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, (name, n) in enumerate(zip(ordered, pool.map(_npm_downloads, ordered), strict=True)):
            if n is not None:
                npm[name] = n
            else:
                failed.append(name)
            if i % 200 == 0:
                print(f"npm {i}/{len(ordered)}", flush=True)
    pypi = {}
    for entry in review["pypi"]:
        p = entry["package"]
        pypi[p] = _get(f"https://pypistats.org/api/packages/{p}/recent")["data"]["last_month"]
        time.sleep(2)  # pypistats asks clients to keep request rates low
    path = SELECTION / f"{date}.json"
    path.write_text(
        json.dumps(
            {"date": date, "npm": npm, "pypi": pypi, "npm_failed": failed},
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def load_review(path: Path | None = None) -> dict[str, Any]:
    return tomllib.loads((path or SELECTION / "review.toml").read_text(encoding="utf-8"))


def ranked(counts: dict[str, int]) -> list[tuple[str, int]]:
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def check(raw: dict[str, Any], review: dict[str, Any]) -> list[str]:
    """Problems that stop the page: unreviewed packages above the cut, missing targets."""
    problems = []
    decided = {e["package"] for e in review["npm"]}
    for name, n in ranked(raw["npm"]):
        if n >= review["cut_npm"] and name not in decided:
            problems.append(f"npm package {name} ({n}) is above the cut and has no decision")
    for e in review["npm"] + review["pypi"]:
        if e["decision"] == "target" and not (TARGETS / f"{e['target']}.toml").exists():
            problems.append(f"{e['package']}: target file {e['target']}.toml is missing")
        if e["decision"] == "excluded" and not e.get("reason"):
            problems.append(f"{e['package']}: excluded without a reason")
    return problems


def render(raw: dict[str, Any], review: dict[str, Any]) -> str:
    problems = check(raw, review)
    if problems:
        raise ValueError("; ".join(problems))
    lines = [
        "# How the audit servers were chosen",
        "",
        f"Downloads in the month to {raw['date']}, read from api.npmjs.org and",
        "pypistats.org by `uv run python -m oncecall.selection fetch` and stored in",
        f"`audit/selection/{raw['date']}.json`. This page is generated from that file and",
        "`audit/selection/review.toml`; do not edit by hand.",
        "",
        "Filters, in order: an MCP server and not a library; at least one write tool; runs",
        "against a local back end with no account, API key or hosted service; telemetry",
        "can be switched off. Packages were reviewed in order of downloads.",
        "",
        "Limits: npm downloads count CI and mirror installs, not users. The npm pool is the",
        f"npm search results for {', '.join(repr(q) for q in NPM_QUERIES)}, so a server",
        "without these keywords is missed. PyPI has no search ranked by downloads, so the",
        "PyPI pool is a hand-written list.",
        f"Lookups that failed after five attempts: {len(raw.get('npm_failed', []))} npm "
        "packages (listed in the JSON file; they are not ranked).",
        review.get("failed_note", ""),
        "",
    ]
    for eco, counts in (("npm", raw["npm"]), ("pypi", raw["pypi"])):
        entries = {e["package"]: e for e in review[eco]}
        cut = review["cut_npm"] if eco == "npm" else 0
        lines += [
            f"## {eco}",
            "",
            "| package | downloads last month | decision |",
            "|---|---:|---|",
        ]
        for name, n in ranked(counts):
            if n < cut or name not in entries:
                continue
            e = entries[name]
            if e["decision"] == "target":
                what = f"audited (`audit/targets/{e['target']}.toml`)"
            elif e["decision"] == "library":
                what = "library, not a server"
            else:
                what = f"excluded: {e['reason']}"
            lines.append(f"| `{name}` | {n:,} | {what} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m oncecall.selection")
    ap.add_argument("action", choices=["fetch", "render"])
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    if args.action == "fetch":
        print(f"saved {fetch(args.date)}")
        return
    raw = json.loads((SELECTION / f"{args.date}.json").read_text(encoding="utf-8"))
    out = ROOT / "audit" / "SELECTION.md"
    out.write_text(render(raw, load_review()), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
