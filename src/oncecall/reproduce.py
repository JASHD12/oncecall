"""``oncecall reproduce <target>``: one audited server, from an installed package (T173).

The audit targets (``audit/targets/*.toml``) and the published round travel with the
package (``oncecall.resources``). ``reproduce`` runs one target the way the audit did:
the pinned server command, a throwaway back end and a temporary home, the same calls
and probes. It prints the row and whether it equals the published row in
``docs/AUDIT.md``. ``--list`` shows the targets and what each needs on this machine.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from typing import Any

from oncecall import audit, resources

#: Verdicts written before T182 split ``not_checked``; they mean the same.
_SAME = {"not_checked": "no verdict", "no_probe": "no verdict", "not_applicable": "no verdict"}


@dataclass
class Need:
    """Something a target needs on this machine."""

    what: str
    present: bool


def needs(target: audit.Target) -> list[Need]:
    """Programs and services the target needs, and whether this machine has them."""
    srv = target.server
    out: list[Need] = []
    program = str(srv["command"][0])
    label = {"npx": "Node.js (npx)", "uvx": "uv (uvx)", "docker": "Docker"}.get(program, program)
    out.append(Need(label, shutil.which(program) is not None))
    text = " ".join([*srv.get("setup", []), *(str(t.get("probe", "")) for t in target.tools)])
    for tool in ("git", "python3"):
        if f"{tool} " in text or f"'{tool} " in text or f'"{tool} ' in text:
            out.append(Need(tool, shutil.which(tool) is not None))
    for service in srv.get("requires", []):
        var = audit.SERVICE_URLS[service]
        out.append(Need(f"a local {service} ({var})", bool(os.environ.get(var))))
    out.append(Need("network once, to download the pinned package", True))
    return out


def listing() -> str:
    """The targets, their pinned packages and what each needs."""
    rows = []
    for t in audit.load_targets():
        srv = t.server
        pkg = f"{srv['package']} {srv['version']} ({srv['ecosystem']})"
        need = ", ".join(("" if n.present else "!") + n.what for n in needs(t)[:-1])
        rows.append((t.name, pkg, need))
    width = max(len(r[1]) for r in rows) + 2
    lines = [f"{'target':<19}{'package':<{width}}needs (missing ones marked !)"]
    lines += [f"{name:<19}{pkg:<{width}}{need}" for name, pkg, need in rows]
    lines.append("")
    lines.append("Each run downloads its pinned package once and works in a throwaway directory.")
    return "\n".join(lines)


def published(name: str) -> dict[str, Any] | None:
    """The target's row in the published round, if it has one."""
    import json

    data = json.loads(resources.published_results().read_text(encoding="utf-8"))
    return next((t for t in data["targets"] if t["target"] == name), None)


def _row(tool: dict[str, Any]) -> tuple[str, Any, str, str]:
    verdict = tool["keyless_retry"]
    return (
        tool.get("case", tool["tool"]),
        tool["hints"].get("idempotentHint"),
        _SAME.get(verdict, verdict),
        audit.classify(tool),
    )


def compare(new: dict[str, Any], old: dict[str, Any] | None) -> tuple[str, bool]:
    """The new row as a table beside the published one, and whether they are equal."""
    mine = {r[0]: r for r in map(_row, new["tools"])}
    theirs = {r[0]: r for r in map(_row, (old or {}).get("tools", []))}
    lines = [
        "| case | declared idempotent | retry, no key | class | published | same |",
        "|---|---|---|---|---|---|",
    ]
    equal = bool(mine) and mine.keys() == theirs.keys()
    for case in [*mine, *[c for c in theirs if c not in mine]]:
        m, t = mine.get(case), theirs.get(case)
        same = m is not None and t is not None and m[1:] == t[1:]
        equal = equal and same
        shown = m or (case, "", "(not run)", "")
        pub = f"{t[2]}, {t[3]}" if t else "(not in the published round)"
        lines.append(
            f"| `{case}` | {shown[1]} | {shown[2]} | {shown[3]} | {pub} | "
            f"{'yes' if same else 'NO'} |"
        )
    return "\n".join(lines), equal


def run(name: str, timeout: float = 120.0) -> tuple[str, int]:
    """Run one target; the text to print and the exit code (0 equal, 1 differs, 2 not run)."""
    found = [t for t in audit.load_targets() if t.name == name]
    if not found:
        names = ", ".join(t.name for t in audit.load_targets())
        return f"no target named {name!r}; the targets are: {names}", 2
    target = found[0]
    missing = [n.what for n in needs(target) if not n.present]
    if missing:
        return f"{name} needs {', '.join(missing)} on this machine (see --list)", 2
    target.server = {**target.server, "home": target.server.get("home", "{home}")}
    srv = target.server
    head = f"{name}: {srv['package']} {srv['version']} ({srv['ecosystem']})"
    record = audit.run_target(target, timeout=timeout)
    if record.get("not_run") or record["error"]:
        reason = record.get("not_run") or record["error"]
        tail = record.get("server_stderr_tail", "")
        return f"{head}\ndid not run: {reason}\n{tail}".rstrip(), 2
    table, equal = compare(record, published(name))
    verdict = (
        "equal to the published row (docs/AUDIT.md)"
        if equal
        else "DIFFERS from the published row (docs/AUDIT.md)"
    )
    return f"{head}\n\n{table}\n\nresult: {verdict}", 0 if equal else 1
