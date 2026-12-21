"""Check every number in the private drafts against web/data/site.json (T178, T179).

The drafts live in the private repository only (`outreach/upstream/` and `launch/`,
never exported). In `outreach/upstream/servers/`, each server note starts with a
header naming the server, version and repeated cases; those must be exactly the
audit's repeated cases, one note per server. Every other
number in a draft's prose must sit inside a claim of `claims.toml`, whose value is read
from site.json, or inside an `allow` entry (a number that is not a result, such as the
14-day wait). Code, links, dates, versions and issue numbers are not results. A work plan
(`WORK_PLANS`) is not a draft: only its names are checked.

Prints OK, or one line per problem and exits 1. Without the folders (the public copy)
there is nothing to check.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = [ROOT / "outreach" / "upstream", ROOT / "launch"]
SITE = ROOT / "web" / "data" / "site.json"
DISCLOSURE = ROOT / "audit" / "disclosure.toml"

#: Work plans for the next session. They are kept in `launch/` because it is never exported
#: and are never posted, so their numbers are not results. Hidden names still count.
WORK_PLANS = {"HANDOVER_M21.md"}

NOT_RESULTS = [
    r"```.*?```",  # code blocks
    r"`[^`]*`",  # inline code
    r"https?://\S+",  # links
    r"\b\d{4}-\d{2}-\d{2}\b",  # dates
    r"\b\d+(?:\.\d+)+\b",  # versions
    r"\b(?:SEP|H|T)-?\d+\b",  # SEP-2575, H23, T178
    r"#\d+\b",  # issue and pull request numbers
    r"\bissue \d+\b",
    r"\bline \d+\b",
    r"\blines \d+(?:-\d+)?\b",
]


def values(site: dict[str, Any]) -> dict[str, Any]:
    """site.json flattened to dotted paths, plus a few counts derived from it."""
    flat: dict[str, Any] = {}

    def walk(prefix: str, node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(f"{prefix}.{k}" if prefix else str(k), v)
        else:
            flat[prefix] = node

    walk("", site)
    repeated = site["audit"]["repeated"]
    rows = site["frameworks"]["rows"]
    flat["audit.repeated_servers"] = len({r["server"] for r in repeated})
    repeats = [r for r in rows if r["effects"] > 1]
    flat["frameworks.repeated_without_retry_option"] = sum(
        "retry" not in r["option"] for r in repeats
    )
    flat["frameworks.default_repeats"] = sum(r["option"] == "default" for r in repeats)
    return flat


def header(text: str) -> tuple[dict[str, str], str]:
    """The `---` header of a server note and the body after it."""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    fields = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in fields.items()}, text[m.end() :]


def unexplained(body: str, covered: list[str]) -> list[str]:
    """Bare numbers in prose that no claim or allow entry covers.

    Positions are kept: what is not a result is blanked with spaces of the same length,
    and a number counts as covered when it lies inside an occurrence of a claim or allow
    text in the original body, so overlapping snippets ("15 of", "of 50 cases") work.
    """
    text = body
    for pattern in NOT_RESULTS:
        text = re.sub(pattern, lambda m: " " * len(m.group(0)), text, flags=re.S)
    mask = [False] * len(body)
    for snippet in covered:
        for m in re.finditer(re.escape(snippet), body):
            mask[m.start() : m.end()] = [True] * (m.end() - m.start())
    return [m.group(0) for m in re.finditer(r"\b\d+\b", text) if not all(mask[m.start() : m.end()])]


def hidden_names(disclosure: Path) -> list[str]:
    """Spellings of projects that may not be named yet (reported, not sent)."""
    names: list[str] = []
    for p in tomllib.loads(disclosure.read_text(encoding="utf-8")).get("project", []):
        if p["status"] == "reported":
            names += [p["name"], *p.get("names", [])]
    return names


def check(folder: Path, site: dict[str, Any], disclosure: Path) -> list[str]:
    """Problems found in the drafts under ``folder``."""
    problems: list[str] = []
    flat = values(site)
    listed = folder / "claims.toml"
    claims = tomllib.loads(listed.read_text(encoding="utf-8")) if listed.exists() else {}
    by_file: dict[str, list[str]] = {}
    for c in claims.get("claim", []):
        path = folder / c["file"]
        if not path.exists():
            problems.append(f"{c['file']}: no such draft")
            continue
        if c["text"] not in path.read_text(encoding="utf-8"):
            problems.append(f"{c['file']}: claim {c['text']!r} not in the text")
        if c["value"] not in flat:
            problems.append(f"{c['file']}: {c['value']} is not in site.json")
        else:
            numbers = [int(n) for n in re.findall(r"\d+", c["text"])]
            if numbers != [flat[c["value"]]]:
                problems.append(
                    f"{c['file']}: {c['text']!r} says {numbers}, site.json "
                    f"{c['value']} = {flat[c['value']]}"
                )
        by_file.setdefault(c["file"], []).append(c["text"])
    for a in claims.get("allow", []):
        by_file.setdefault(a["file"], []).append(a["text"])

    expected: dict[str, tuple[str, set[str]]] = {}
    for r in site["audit"]["repeated"]:
        version, cases = expected.get(r["server"], (r["version"], set()))
        expected[r["server"]] = (version, cases | {r["case"]})
    seen: set[str] = set()
    hidden = [n.lower() for n in hidden_names(disclosure)]
    for path in sorted(folder.rglob("*.md")):
        rel = path.relative_to(folder).as_posix()
        text = path.read_text(encoding="utf-8")
        found = [n for n in hidden if n in text.lower()]
        if found:
            problems.append(f"{rel}: names {found[0]!r}, which may not be named yet (H12)")
        if rel in WORK_PLANS:
            continue
        fields, body = header(text)
        if "server" in fields:
            server = fields["server"]
            seen.add(server)
            if server not in expected:
                problems.append(f"{rel}: {server} has no repeated case in the audit")
            else:
                version, cases = expected[server]
                listed = {c.strip() for c in fields.get("cases", "").split(";") if c.strip()}
                if fields.get("version") != version:
                    problems.append(f"{rel}: version {fields.get('version')}, audit {version}")
                if listed != cases:
                    problems.append(f"{rel}: cases {sorted(listed)}, audit {sorted(cases)}")
                for case in cases:
                    if case.split(" (")[0] not in body:
                        problems.append(f"{rel}: case {case!r} not mentioned")
        for n in unexplained(body, by_file.get(rel, [])):
            problems.append(f"{rel}: number {n} is not a checked claim (claims.toml)")
    if (folder / "servers").exists():
        for server in sorted(set(expected) - seen):
            problems.append(f"no note for {server} (servers/)")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Check the drafts; print OK or the problems."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--folder", type=Path, action="append", help="default: " + ", ".join(
        f.relative_to(ROOT).as_posix() for f in FOLDERS))  # fmt: skip
    a = p.parse_args(argv)
    folders = [f for f in (a.folder or FOLDERS) if f.exists()]
    if not folders:
        print("draft_numbers: no drafts here (the public copy); nothing to check")
        return 0
    site = json.loads(SITE.read_text(encoding="utf-8"))
    problems = [f"{f.name}/{line}" for f in folders for line in check(f, site, DISCLOSURE)]
    for line in problems:
        print(line)
    print("draft_numbers: OK" if not problems else f"draft_numbers: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
