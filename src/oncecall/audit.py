"""Audit round runner: other people's MCP servers under the same retry test.

Each target is a TOML file in ``audit/targets/``: a pinned package version, the
command that starts the server on stdio, setup commands for a throwaway back end
(a temporary directory, never a live service), and tool cases for the checker.

    oncecall audit                       # all targets -> audit/results/<round>.json
    oncecall audit --target git --tool git_commit     # reproduce one case
    oncecall audit --report              # rebuild docs/AUDIT.md from the results

Rules (docs/PLAN.md): versions pinned; only local back ends; nothing from a target
package is run except the server itself; findings go to maintainers first.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import subprocess
import tempfile
import tomllib
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anyio
from mcp import Client, StdioServerParameters

from oncecall import resources
from oncecall.check.mcp_check import (
    ClientFactory,
    ToolCase,
    _substitute,
    check_tools,
    parse_cases,
)

ROOT = resources.REPO
TARGETS = resources.audit_targets()
#: Targets contributed by others (T177): a second, labelled table; `audit/SELECTION.md`
#: stays the rule for the main one. Results come only from the repository's audit.yml.
CONTRIB = resources.REPO / "audit" / "contrib"
CONTRIB_ROUND = "contrib"
PROXIED_ROUND = "proxied1"
DISCLOSURE = resources.REPO / "audit" / "disclosure.toml"
EMBARGO_DAYS = 14
RESULTS = ROOT / "audit" / "results"

#: Environment variables a target server may see: what it needs to start and to
#: download its pinned package through this machine's proxy. Nothing else, so that
#: tokens in the caller's environment never reach third-party code.
PASS_ENV = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "HTTPS_PROXY",
    "HTTP_PROXY",
    "NO_PROXY",
    "https_proxy",
    "http_proxy",
    "no_proxy",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "NODE_EXTRA_CA_CERTS",
    "UV_NATIVE_TLS",
    "UV_SYSTEM_CERTS",
    "NPM_CONFIG_CAFILE",
    "npm_config_cafile",
)

#: Local database services a target may need, and the variable that holds the
#: connection string of a throwaway instance (a CI service container). Without it
#: the target is recorded as not run, never guessed.
SERVICE_URLS = {
    "postgres": "ONCECALL_AUDIT_POSTGRES_URL",
    "mongodb": "ONCECALL_AUDIT_MONGODB_URL",
    "redis": "ONCECALL_AUDIT_REDIS_URL",
}


@dataclass
class Target:
    name: str
    path: Path
    server: dict[str, Any]
    tools: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> Target:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return cls(path.stem, path, data["server"], data.get("tool", []))


def load_targets(name: str | None = None, folder: Path | None = None) -> list[Target]:
    folder = folder or TARGETS
    targets = [Target.load(p) for p in sorted(folder.glob("*.toml"))]
    if name is not None:
        targets = [t for t in targets if t.name == name]
        if not targets:
            raise SystemExit(f"no target named {name!r} in {folder}")
    return targets


def missing_services(target: Target) -> list[str]:
    """Services the target requires whose connection variable is not set."""
    return [s for s in target.server.get("requires", []) if not os.environ.get(SERVICE_URLS[s])]


def _mapping(target: Target, backend: Path, run: str) -> dict[str, str]:
    """Placeholders: {backend}, {run} (fresh per run), {home} and service URLs."""
    mapping = {"backend": str(backend), "run": run, "home": str(backend / "home")}
    for service, var in SERVICE_URLS.items():
        if os.environ.get(var):
            mapping[f"{service}_url"] = os.environ[var].rstrip("/")
    return mapping


def _launch(
    target: Target, backend: Path, mapping: dict[str, str] | None = None
) -> StdioServerParameters:
    """Start the server through ``sh`` so env assignments and stderr capture are explicit.

    With ``home`` set, the server gets that directory as HOME, so it writes its own
    configuration and caches into the throwaway back end, never the real home.
    """
    srv = target.server
    mapping = mapping or {"backend": str(backend)}
    env = " ".join(
        f"{k}={shlex.quote(str(_substitute(str(v), mapping)))}"
        for k, v in srv.get("env", {}).items()
    )
    cmd = " ".join(shlex.quote(str(_substitute(str(a), mapping))) for a in srv["command"])
    prefix = f"export {env}; " if env else ""
    errlog = shlex.quote(f"{backend}/server.err")
    line = f"{prefix}exec {cmd} 2>>{errlog}"
    env_pass = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    if "home" in srv:
        home = Path(_substitute(srv["home"], mapping))
        home.mkdir(parents=True, exist_ok=True)
        env_pass["HOME"] = str(home)
        # Package caches stay shared, so a run does not download every package again.
        real_home = Path(os.environ.get("HOME", str(Path.home())))
        env_pass["UV_CACHE_DIR"] = os.environ.get("UV_CACHE_DIR", str(real_home / ".cache/uv"))
        env_pass["NPM_CONFIG_CACHE"] = os.environ.get("NPM_CONFIG_CACHE", str(real_home / ".npm"))
    return StdioServerParameters(command="sh", args=["-c", line], env=env_pass)


#: Runs the cases of one target against its server; one result row per case.
Rows = Callable[[ClientFactory, list[ToolCase]], Awaitable[list[dict[str, Any]]]]


async def _direct(make_client: ClientFactory, cases: list[ToolCase]) -> list[dict[str, Any]]:
    return [r.to_dict() for r in await check_tools(make_client, cases)]


def run_target(
    target: Target, tool: str | None = None, timeout: float = 120.0, rows: Rows = _direct
) -> dict[str, Any]:
    """Run one target in a fresh temporary back end and return its result record."""
    srv = target.server
    mode = srv.get("mode", "auto")
    record: dict[str, Any] = {
        "target": target.name,
        "package": srv["package"],
        "version": srv["version"],
        "ecosystem": srv["ecosystem"],
        "source": srv.get("source", ""),
        "selection": srv.get("selection", ""),
        **({"contributed_by": srv["contributed_by"]} if "contributed_by" in srv else {}),
        "mode": mode,
        "error": None,
        "not_run": None,
        "server_stderr_tail": "",
        "tools": [],
    }
    missing = missing_services(target)
    if missing:
        names = ", ".join(SERVICE_URLS[s] for s in missing)
        record["not_run"] = f"needs a local {' and '.join(missing)} ({names} not set)"
        return record
    run = secrets.token_hex(4)
    with tempfile.TemporaryDirectory(prefix=f"oncecall-{target.name}-") as tmp:
        backend = Path(tmp)
        mapping = _mapping(target, backend, run)
        setup_error = None
        for cmd in srv.get("setup", []):
            done = subprocess.run(
                _substitute(cmd, mapping),
                shell=True,
                timeout=300,
                capture_output=True,
                text=True,
            )
            if done.returncode != 0:
                setup_error = f"setup failed: {cmd[:80]}: {done.stderr.strip()[-200:]}"
                break
        raw = [
            _substitute(t, mapping)
            for t in target.tools
            if tool is None or tool in (t["name"], t.get("label"))
        ]
        cases = parse_cases(raw, target.path.parent, backend)
        params = _launch(target, backend, mapping)
        try:
            if setup_error:
                raise RuntimeError(setup_error)
            results = anyio.run(
                rows,
                lambda: Client(params, read_timeout_seconds=timeout, mode=mode),
                cases,
            )
            error = None
        except Exception as exc:  # the server failed to start or crashed
            results, error = [], f"{type(exc).__name__}: {exc}"[:300]
        for r in results:
            r["notes"] = [
                re.sub(
                    r"([-_])[0-9a-f]{8}\b",
                    r"\1{tag}",
                    n.replace(str(backend), "{backend}").replace(run, "{run}"),
                )
                for n in r["notes"]
            ]
        server_err = (
            (backend / "server.err").read_text(errors="replace")[-600:]
            if (backend / "server.err").exists()
            else ""
        )
        server_err = server_err.replace(str(backend), "{backend}").replace(run, "{run}")
    record["error"] = error
    record["server_stderr_tail"] = server_err if error else ""
    record["tools"] = results
    return record


def run_round(
    round_name: str,
    date: str,
    targets: Sequence[str] | None,
    tool: str | None,
    base: dict[str, Any] | None = None,
    folder: Path | None = None,
    rows: Rows = _direct,
) -> dict[str, Any]:
    """Run the named targets (all when None).

    With ``base`` (a stored round), every row of the base that was not run again is
    kept and marked ``carried_from``, so a round can add servers without running
    the old ones again, and says where each kept row comes from.
    """
    chosen = (
        load_targets(folder=folder)
        if not targets
        else [t for n in targets for t in load_targets(n, folder)]
    )
    data = {
        "round": round_name,
        "date": date,
        "targets": [run_target(t, tool, rows=rows) for t in chosen],
    }
    return merge_rounds(base, data) if base is not None else data


def merge_rounds(base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Rows of ``new`` plus the rows of ``base`` for targets that ``new`` did not run."""
    ran = {r["target"] for r in new["targets"]}
    carried = [
        {**row, "carried_from": row.get("carried_from", base["round"])}
        for row in base["targets"]
        if row["target"] not in ran
    ]
    rows = sorted(carried + list(new["targets"]), key=lambda r: r["target"])
    return {**new, "targets": rows}


def reproduce_command(target: str, case: str) -> str:
    return f"uv run oncecall audit --target {target} --tool {shlex.quote(case)}"


def classify(tool: dict[str, Any]) -> str:
    """The three result classes of the method, plus the cases that gave no verdict."""
    verdict = tool["keyless_retry"]
    if tool["hint_false"]:
        return "false hint"
    if verdict == "repeats":
        return "repeats, no claim"
    if verdict == "safe":
        return "safe"
    return "no verdict"


def summarize(data: dict[str, Any]) -> dict[str, int]:
    """Counts for the summary line; computed from the stored round, never typed in."""
    ran = [t for t in data["targets"] if not t.get("not_run") and not t["error"]]
    cases = [r for t in ran for r in t["tools"]]
    counts = {
        "targets": len(data["targets"]),
        "ran": len(ran),
        "not_run": sum(1 for t in data["targets"] if t.get("not_run")),
        "errors": sum(1 for t in data["targets"] if t["error"]),
        "cases": len(cases),
    }
    for cls in ("false hint", "repeats, no claim", "safe", "no verdict"):
        counts[cls] = sum(1 for r in cases if classify(r) == cls)
    return counts


def _carried_note(data: dict[str, Any]) -> list[str]:
    """A sentence naming the rows taken over from an earlier round, if any."""
    carried: dict[str, list[str]] = {}
    for row in data["targets"]:
        if row.get("carried_from"):
            carried.setdefault(row["carried_from"], []).append(row["target"])
    lines: list[str] = []
    for src, names in sorted(carried.items()):
        listed = ", ".join(f"`{n}`" for n in names)
        lines += [f"Taken over unchanged from `{src}` (not run again): {listed}.", ""]
    return lines


def may_name(package: str, as_of: str, disclosure: Path | None = None) -> bool:
    """Whether a finding about ``package`` may be published on ``as_of`` (YYYY-MM-DD).

    Only if `audit/disclosure.toml` lists the project as already public upstream or as
    documented behaviour, or as reported with a `sent` date at least 14 days earlier.
    A project that is not listed has not been told, so the answer is no.
    """
    import datetime as dt

    path = disclosure or DISCLOSURE
    projects = tomllib.loads(path.read_text(encoding="utf-8")).get("project", [])
    for p in projects:
        names = [n.lower() for n in [p["name"], *p.get("names", [])]]
        if not any(n in package.lower() for n in names):
            continue
        if p["status"] in ("known_upstream", "no_defect"):
            return True
        if p["status"] == "reported" and p.get("sent"):
            sent = dt.date.fromisoformat(p["sent"])
            return dt.date.fromisoformat(as_of) >= sent + dt.timedelta(days=EMBARGO_DAYS)
        return False
    return False


def render_contrib(contrib: dict[str, Any], disclosure: Path | None = None) -> list[str]:
    """The second table: contributed targets, with false hints withheld until allowed.

    Whether a finding may be shown is judged at the date of the contributed round, so
    the page changes only when audit.yml computes a new round.
    """
    lines = [
        "## Contributed targets (second table)",
        "",
        f"Round `{contrib['round']}`, run on {contrib['date']} by the repository's own",
        "audit workflow (`.github/workflows/audit.yml`). These servers were proposed by",
        "contributors (`audit/contrib/`), not chosen by `audit/SELECTION.md`, so they are not",
        "part of the summary above. A false hint found here goes to the maintainers first;",
        f"the target's rows appear {EMBARGO_DAYS} days after the report was sent.",
        "",
    ]
    withheld = 0
    for t in contrib["targets"]:
        hidden = any(r["hint_false"] for r in t["tools"]) and not may_name(
            t["package"], contrib["date"], disclosure
        )
        if hidden:
            withheld += 1
            continue
        by = f" Contributed by: {t['contributed_by']}." if t.get("contributed_by") else ""
        lines += [
            f"### {t['target']}: `{t['package']}` {t['version']} ({t['ecosystem']})",
            "",
            f"Proposed because: {t['selection']}. Source: {t['source']}.{by}",
            "",
        ]
        if t.get("not_run") or t["error"]:
            lines += [f"Did not run: {t.get('not_run') or t['error']}", ""]
            continue
        lines += ["| case | retry, no key | class | notes |", "|---|---|---|---|"]
        for r in t["tools"]:
            notes = "; ".join(r["notes"]).replace("|", "/").replace("\n", " ")
            case = r.get("case", r["tool"])
            lines.append(f"| `{case}` | {r['keyless_retry']} | {classify(r)} | {notes} |")
        lines.append("")
    if withheld:
        lines += [
            f"Withheld: {withheld} contributed target(s) with a finding that is with the",
            "maintainers (`audit/disclosure.toml`).",
            "",
        ]
    return lines


def render_markdown(
    data: dict[str, Any],
    contrib: dict[str, Any] | None = None,
    proxied: dict[str, Any] | None = None,
) -> str:
    """docs/AUDIT.md from a stored round (and the contributed and proxied ones, if any)."""
    c = summarize(data)
    lines = [
        "# Audit",
        "",
        f"Round `{data['round']}`, run on {data['date']}. Generated by "
        "`uv run oncecall audit --report` from "
        f"`audit/results/{data['round']}.json`; do not edit by hand.",
        "",
        f"Summary: {c['targets']} servers; {c['ran']} ran, {c['not_run']} not run, "
        f"{c['errors']} failed to run. {c['cases']} write-tool cases: "
        f"{c['false hint']} with a false hint, {c['repeats, no claim']} repeated without "
        f"claiming to be safe, {c['safe']} safe, {c['no verdict']} without a verdict.",
        "",
        *_carried_note(data),
        "Method: for each write tool, one call whose response is treated as lost, then the",
        "same call again (what an MCP client sends after a broken stream). A probe reads",
        "the state before, after the call and after the retry. Classes:",
        "",
        "- **false hint**: the tool declares `idempotentHint` or `readOnlyHint`, and the",
        "  retry changed the state again. A defect to report to the maintainers.",
        "- **repeats, no claim**: the retry changed the state again, and the tool does not",
        "  claim otherwise. Expected under the current protocol; counted, not blamed.",
        "- **safe**: the retry left the state as the first call did (often because the",
        "  retry was refused, see notes).",
        "",
        "Each server ran in a temporary directory or a throwaway database, never against a",
        "live service. How the servers were chosen: `audit/SELECTION.md`.",
        "",
    ]
    findings = []
    for t in data["targets"]:
        lines += [
            f"## {t['target']}: `{t['package']}` {t['version']} ({t['ecosystem']})",
            "",
            f"Selected because: {t['selection']}. Source: {t['source']}",
            "",
        ]
        if t.get("run_in"):
            lines += [f"Run in: {t['run_in']}.", ""]
        if t.get("not_run"):
            lines += [f"Not run: {t['not_run']}.", ""]
            continue
        if t["error"]:
            lines += [f"Did not run: {t['error']}", ""]
            continue
        lines += [
            "| case | declared idempotent | retry, no key | class | notes |",
            "|---|---|---|---|---|",
        ]
        for r in t["tools"]:
            idem = r["hints"].get("idempotentHint")
            cls = classify(r)
            shown = f"**{cls}**" if cls == "false hint" else cls
            notes = "; ".join(r["notes"]).replace("|", "/").replace("\n", " ")
            case = r.get("case", r["tool"])
            lines.append(f"| `{case}` | {idem} | {r['keyless_retry']} | {shown} | {notes} |")
            if r["hint_false"]:
                findings.append((t, r))
        lines.append("")
    lines += ["## Findings", ""]
    if not findings:
        lines.append("None in this round: no declared hint was contradicted.")
    for t, r in findings:
        case = r.get("case", r["tool"])
        lines.append(
            f"- `{t['package']}` {t['version']}, tool `{r['tool']}`: declares "
            f"`idempotentHint: true` or `readOnlyHint: true`, and a retry with the same "
            f"arguments changed the state again. Reproduce: "
            f"`{reproduce_command(t['target'], case)}`. "
            "Status: not yet reported to the maintainers."
        )
    if proxied is not None:
        from oncecall import audit_proxied

        lines += ["", *audit_proxied.render(data, proxied)]
    if contrib is not None:
        lines += ["", *render_contrib(contrib)]
        while lines[-1] == "":
            lines.pop()
    return "\n".join(lines) + "\n"


def document(data: dict[str, Any]) -> str:
    """docs/AUDIT.md with every committed round."""
    return render_markdown(data, stored_contrib(), stored_proxied())


def stored_round(name: str) -> dict[str, Any] | None:
    """A round computed by audit.yml, if it is committed."""
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def stored_contrib() -> dict[str, Any] | None:
    """The contributed round."""
    return stored_round(CONTRIB_ROUND)


def stored_proxied() -> dict[str, Any] | None:
    """The audited cases with the proxy in front (T207)."""
    return stored_round(PROXIED_ROUND)


def save_round(data: dict[str, Any]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{data['round']}.json"
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
