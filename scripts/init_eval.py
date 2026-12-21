"""How far `oncecall init` gets on the audit targets (T172, docs/INIT.md).

    uv run python scripts/init_eval.py --record   # list each target's tools (network once)
    uv run python scripts/init_eval.py            # rebuild the table in docs/INIT.md

`--record` starts each server in `audit/targets/` the way the audit does (a throwaway
back end, the pinned command), lets the client initialise, calls `tools/list` and
nothing else, and stores the lists in `audit/results/init-tools.json`. A target that
needs a database gets the address from the audit's variables; without one it is
recorded as not run. The table is computed from the stored lists and the hand-written
targets only; the method is in docs/INIT.md, written before the first computation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

import anyio
from mcp import Client

from oncecall import audit, init
from oncecall.check.mcp_check import _substitute
from oncecall.target import first_error

ROOT = Path(__file__).resolve().parent.parent
STORED = ROOT / "audit" / "results" / "init-tools.json"
DOC = ROOT / "docs" / "INIT.md"
START, END = "<!-- init-table:start -->", "<!-- init-table:end -->"


def record_target(target: audit.Target, timeout: float = 180.0) -> dict[str, Any]:
    srv = target.server
    row: dict[str, Any] = {"target": target.name, "package": srv["package"],
                           "version": srv["version"], "error": None, "tools": []}  # fmt: skip
    missing = audit.missing_services(target)
    if missing:
        row["error"] = f"not run: needs a local {', '.join(missing)}"
        return row
    with tempfile.TemporaryDirectory(prefix=f"oncecall-init-{target.name}-") as tmp:
        backend = Path(tmp)
        mapping = audit._mapping(target, backend, "init")
        for cmd in srv.get("setup", []):
            subprocess.run(_substitute(cmd, mapping), shell=True, timeout=300,
                           capture_output=True, text=True)  # fmt: skip
        params = audit._launch(target, backend, mapping)
        mode = srv.get("mode", "auto")
        try:
            tools = anyio.run(
                init.list_tools,
                lambda: Client(params, read_timeout_seconds=timeout, mode=mode),
            )
            row["tools"] = [t.to_dict() for t in tools]
        except Exception as exc:
            err = backend / "server.err"
            tail = err.read_text(errors="replace").strip().splitlines()[-1:] if err.exists() else []
            row["error"] = (first_error(exc) + (f" (server: {tail[0][:120]})" if tail else ""))[
                :240
            ].replace(str(backend), "{backend}")
    return row


def record(names: list[str] | None) -> None:
    targets = [t for t in audit.load_targets() if not names or t.name in names]
    old = json.loads(STORED.read_text()) if STORED.exists() else {"targets": []}
    rows = {r["target"]: r for r in old["targets"]}
    for t in targets:
        print(f"{t.name} ...", flush=True)
        rows[t.name] = record_target(t)
        print(f"  {len(rows[t.name]['tools'])} tools; {rows[t.name]['error'] or 'ok'}")
    data = {
        "date": dt.datetime.now(dt.UTC).date().isoformat(),
        "note": "tools/list of each audit target, recorded by scripts/init_eval.py --record",
        "targets": [rows[k] for k in sorted(rows)],
    }
    STORED.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _probe_kind(probe: dict[str, Any] | None) -> str:
    if not probe:
        return "none"
    return "tool" if "tool" in probe else ("file" if "file" in probe else "command")


def evaluate(row: dict[str, Any], target_path: Path) -> dict[str, Any]:
    """One table row: what init drafted against what a person wrote (docs/INIT.md)."""
    spec = tomllib.loads(target_path.read_text(encoding="utf-8"))
    cases = spec.get("tool", [])
    tools = [init.ToolInfo.from_dict(t) for t in row["tools"]]
    drafts = {d.name: d for d in init.plan(tools) if not d.disabled}
    covered = [c for c in cases if c["name"] in drafts]
    edited = 0
    for c in covered:
        mine, theirs = drafts[c["name"]].arguments, c.get("arguments", {})
        edited += sum(1 for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
        edited += int(drafts[c["name"]].key_argument != c.get("key_argument"))
    tool_probes = [c for c in covered if _probe_kind(c.get("probe")) == "tool"]
    right = sum(
        1 for c in tool_probes if (drafts[c["name"]].probe or {}).get("tool") == c["probe"]["tool"]
    )
    return {
        "target": row["target"],
        "run": row["error"] is None,
        "listed": len(tools),
        "drafted": len(drafts),
        "cases": len(cases),
        "covered": len(covered),
        "fields_edited": edited,
        "tool_probes": len(tool_probes),
        "probes_right": right,
        "other_probes": sum(
            1 for c in covered if _probe_kind(c.get("probe")) in ("file", "command")
        ),
        "todo": sum(len(d.todos()) for d in drafts.values()),
        "error": row["error"],
    }


def table(rows: list[dict[str, Any]]) -> str:
    head = (
        "| target | tools listed | drafted | cases in the target | covered | fields edited "
        "| tool probes: proposed right / in the target | file or command probes | TODO left |"
    )
    lines = [head, "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if not r["run"]:
            lines.append(
                f"| {r['target']} | not recorded: {r['error']} | | {r['cases']} | | | | | |"
            )
            continue
        lines.append(
            f"| {r['target']} | {r['listed']} | {r['drafted']} | {r['cases']} | {r['covered']} "
            f"| {r['fields_edited']} | {r['probes_right']} / {r['tool_probes']} "
            f"| {r['other_probes']} | {r['todo']} |"
        )
    run = [r for r in rows if r["run"]]
    total = {k: sum(r[k] for r in run) for k in
             ("listed", "drafted", "cases", "covered", "fields_edited", "tool_probes",
              "probes_right", "other_probes", "todo")}  # fmt: skip
    lines.append(
        f"| **all {len(run)} recorded** | {total['listed']} | {total['drafted']} "
        f"| {total['cases']} | {total['covered']} | {total['fields_edited']} "
        f"| {total['probes_right']} / {total['tool_probes']} | {total['other_probes']} "
        f"| {total['todo']} |"
    )
    return "\n".join(lines)


def compute() -> tuple[str, list[dict[str, Any]]]:
    data = json.loads(STORED.read_text(encoding="utf-8"))
    targets = {t.name: t.path for t in audit.load_targets()}
    rows = [evaluate(r, targets[r["target"]]) for r in data["targets"] if r["target"] in targets]
    note = f"Tool lists recorded on {data['date']} (`audit/results/init-tools.json`)."
    return note + "\n\n" + table(rows), rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--record", action="store_true", help="list the targets' tools first")
    ap.add_argument("--target", action="append", help="only this target when recording")
    args = ap.parse_args()
    if args.record:
        record(args.target)
    block, _ = compute()
    doc = DOC.read_text(encoding="utf-8")
    head, rest = doc.split(START, 1)
    DOC.write_text(head + START + "\n" + block + "\n" + END + rest.split(END, 1)[1], "utf-8")
    print(block)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    sys.exit(main())
