"""Which layer retries? Agent frameworks and protocol clients under the same faults.

For every framework, option and fault: start the simulated payments service (no
keys) over Streamable HTTP, put the fault proxy in front of it, and run the
framework's driver in a throwaway environment. The driver's model is scripted to
ask for one payment and then stop, so a second arrival of the call came from the
framework or the protocol client.

    uv run oncecall frameworks                            # every case -> results
    uv run oncecall frameworks --framework langgraph --option retry-policy \\
        --fault lost_response                             # reproduce one case
    uv run oncecall frameworks --report                   # rebuild docs/FRAMEWORKS.md
    uv run oncecall frameworks --round frameworks2 --jobs 6   # round 2 (ROUND2.md)
"""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from oncecall.audit import PASS_ENV, RESULTS, ROOT

__all__ = [
    "CONFIG",
    "REPORT",
    "RESULTS",
    "ROOT",
    "load_config",
    "merge_rows",
    "render_markdown",
    "run_all",
]

CONFIG = ROOT / "audit" / "frameworks" / "frameworks.toml"
#: Round 2's version sets (T190); the rule is in audit/frameworks/ROUND2.md.
CONFIG2 = ROOT / "audit" / "frameworks" / "frameworks2.toml"
#: Faults the driver injects itself after the tool returned; the proxy forwards everything.
DRIVER_FAULTS = {"error_after_return": {"raise_after_return": True}}
REPORT = ROOT / "docs" / "FRAMEWORKS.md"
#: Longer than every framework default timeout seen (300 s), so the framework decides.
DRIVER_TIMEOUT = 1200


def load_config() -> dict[str, Any]:
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_port(port: int, timeout: float = 30.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise RuntimeError(f"port {port} did not open")


def package_name(spec: str) -> str:
    """`langchain[mcp]==1.7.0` -> `langchain`."""
    return re.split(r"[\[=<>!~ ;]", spec, maxsplit=1)[0]


def _uv_base(packages: list[str], exclude_newer: str) -> list[str]:
    cmd = ["uv", "run", "--quiet", "--isolated", "--no-project", "--exclude-newer", exclude_newer]
    for p in packages:
        cmd += ["--with", p]
    return cmd


def resolved_versions(packages: list[str], exclude_newer: str) -> dict[str, str]:
    """The versions `uv` resolves for these packages (same resolution as the driver's)."""
    names = [package_name(p) for p in packages]
    code = (
        "import importlib.metadata as m, json; "
        f"print(json.dumps({{n: m.version(n) for n in {names!r} + ['mcp']}}))"
    )
    try:
        out = subprocess.run(
            [*_uv_base(packages, exclude_newer), "python", "-I", "-c", code],
            capture_output=True, text=True, timeout=600, check=False,
        )  # fmt: skip
        found: dict[str, str] = json.loads(out.stdout.strip().splitlines()[-1])
        return found
    except (subprocess.TimeoutExpired, ValueError, IndexError):
        return {}


def normalise(text: str) -> str:
    """Remove what changes on every run: local ports, LangChain message ids and the
    machine's path to the drivers."""
    text = re.sub(r"(?:/[^\s\"']+)?/audit/frameworks/drivers/", "audit/frameworks/drivers/", text)
    text = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:{port}", text)
    return re.sub(r"\blc_[0-9a-f-]+", "lc_{id}", text)


def _read_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln]


def run_case(
    framework: dict[str, Any], option: str, fault: str, cfg: dict[str, Any]
) -> dict[str, Any]:
    """One framework, one option, one fault; returns the measured record."""
    opt = framework["options"][option]
    driver_opt = {**opt, **DRIVER_FAULTS.get(fault, {})}
    proxy_fault = "none" if fault in DRIVER_FAULTS else fault
    with tempfile.TemporaryDirectory(prefix="oncecall-fw-") as tmp:
        d = Path(tmp)
        world_port, proxy_port = _free_port(), _free_port()
        world = subprocess.Popen(
            [sys.executable, "-m", "oncecall.cli", "world", "--service", "payments",
             "--mode", "no_keys", "--transport", "http", "--port", str(world_port),
             "--truth", str(d / "truth.jsonl")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        proxy = subprocess.Popen(
            [sys.executable, "-m", "oncecall.faults.http_proxy",
             "--upstream", f"http://127.0.0.1:{world_port}", "--port", str(proxy_port),
             "--fault", proxy_fault, "--delay", str(cfg["delay_seconds"]),
             "--log", str(d / "calls.jsonl")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            _wait_port(world_port)
            _wait_port(proxy_port)
            cmd = _uv_base(framework["packages"], cfg["exclude_newer"])
            driver = CONFIG.parent / framework["driver"]
            cmd += ["python", "-I", str(driver), f"http://127.0.0.1:{proxy_port}/mcp",
                    json.dumps(driver_opt)]  # fmt: skip
            env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
            env["OPENAI_AGENTS_DISABLE_TRACING"] = "1"
            driver_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                cwd=d,
                start_new_session=True,  # so a time-out stops uv and the driver it started
            )
            try:
                out, err = driver_proc.communicate(timeout=DRIVER_TIMEOUT)
                lines = [ln for ln in out.splitlines() if ln.startswith("RESULT ")]
                result = (
                    json.loads(lines[-1][7:])
                    if lines
                    else {"outcome": "driver failed", "seen": err.strip()[-300:]}
                )
            except subprocess.TimeoutExpired:
                os.killpg(driver_proc.pid, signal.SIGKILL)
                driver_proc.communicate()
                result = {"outcome": f"no answer within {DRIVER_TIMEOUT} s", "seen": ""}
            time.sleep(1.0)
        finally:
            for p in (proxy, world):
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=5)
        calls = _read_lines(d / "calls.jsonl")
        effects = _read_lines(d / "truth.jsonl")
    tool_calls = [c for c in calls if "tools/call" in c["methods"]]
    return {
        "framework": framework["name"],
        "packages": framework["packages"],
        "option": option,
        "option_settings": opt,
        "fault": fault,
        "calls_arrived": len(tool_calls),
        "same_request_id": len({json.dumps(c["ids"]) for c in tool_calls}) <= 1,
        "initialize_count": sum(1 for c in calls if "initialize" in c["methods"]),
        "requests": [
            f"{c['http']} {','.join(m for m in c['methods'] if m) or '-'}".strip() for c in calls
        ],
        "effects": len(effects),
        "outcome": result.get("outcome"),
        "model_turns": result.get("model_turns"),
        "mcp_version": result.get("mcp_version"),
        "seen_by_model": normalise(result.get("seen", "")),
    }


def round2_plan(cfg2: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Round 2's frameworks, one entry per version set, in config order: the round 1
    set of every framework, then the sets of frameworks2.toml. An "older" set keeps its
    candidates; :func:`choose_older` picks one."""
    cfg1 = load_config()
    cfg2 = cfg2 if cfg2 is not None else tomllib.loads(CONFIG2.read_text(encoding="utf-8"))
    by_name = {fw["name"]: fw for fw in cfg1["framework"]}
    plan = [{**fw, "set": "round1"} for fw in cfg1["framework"]]
    for s in cfg2["set"]:
        fw = by_name[s["framework"]]
        entry = {**fw, "set": s["name"]}
        if "packages" in s:
            entry["packages"] = s["packages"]
        else:
            entry["candidates"] = s["candidates"]
            entry["packages"] = s["candidates"][0]
        plan.append(entry)
    for entry in plan:
        entry["faults"] = [*cfg1["faults"], *cfg2.get("extra_faults", {}).get(entry["name"], [])]
    return plan


def choose_older(entry: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """The first candidate whose driver reaches the call with no fault (ROUND2.md)."""
    tried = []
    for packages in entry["candidates"]:
        probe = run_case({**entry, "packages": packages}, "default", "none", cfg)
        seen = probe["seen_by_model"][:160]
        tried.append({"packages": packages, "calls": probe["calls_arrived"],
                      "outcome": probe["outcome"], "seen": seen})  # fmt: skip
        if probe["calls_arrived"] >= 1:
            return {**entry, "packages": packages, "probes": tried}
    return {**entry, "packages": [], "probes": tried}


def run_round2(jobs: int = 4, framework: str | None = None) -> dict[str, Any]:
    """Every case of round 2, `jobs` at a time; returns the round's data (no date)."""
    cfg1 = load_config()
    cfg2 = tomllib.loads(CONFIG2.read_text(encoding="utf-8"))
    cfg = {**cfg1, "exclude_newer": cfg2["exclude_newer"]}
    plan = [e for e in round2_plan(cfg2) if not framework or e["name"] == framework]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        chosen = list(pool.map(lambda e: choose_older(e, cfg) if "candidates" in e else e, plan))
    probes = {f"{e['name']}|{e['set']}": e["probes"] for e in chosen if "probes" in e}
    runnable = [e for e in chosen if e["packages"]]
    cases = [(e, opt, flt) for e in runnable for opt in e["options"] for flt in e["faults"]]

    def one(case: tuple[dict[str, Any], str, str]) -> dict[str, Any]:
        e, opt, flt = case
        row = run_case(e, opt, flt, cfg)
        row["set"] = e["set"]
        row["resolved"] = resolved_versions(e["packages"], cfg["exclude_newer"])
        return row

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(one, cases))
    return {
        "exclude_newer": cfg["exclude_newer"],
        "rows": rows,
        "probes": probes,
        "no_older": cfg2.get("no_older", {}),
    }


def differences(rows: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Pairs of rows of one framework, option and fault from two version sets whose calls
    or payments differ (ROUND2.md, "What counts as a difference")."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["framework"], r["option"], r["fault"]), []).append(r)
    pairs = []
    for group in groups.values():
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                if (a["calls_arrived"], a["effects"]) != (b["calls_arrived"], b["effects"]):
                    pairs.append((a, b))
    return pairs


def confirm(data: dict[str, Any], jobs: int = 4) -> dict[str, Any]:
    """Run both rows of every differing pair once more; a pair counts only if both
    reruns give the same numbers as the first run."""
    cfg1 = load_config()
    cfg = {**cfg1, "exclude_newer": data["exclude_newer"]}
    plan = {(e["name"], e["set"]): e for e in round2_plan()}
    pairs = differences(data["rows"])
    todo = {(r["framework"], r["set"], r["option"], r["fault"]): r for p in pairs for r in p}

    def again(key: tuple[str, str, str, str]) -> tuple[tuple[str, str, str, str], dict[str, Any]]:
        name, set_name, opt, flt = key
        entry = {**plan[(name, set_name)], "packages": todo[key]["packages"]}
        return key, run_case(entry, opt, flt, cfg)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        reruns = dict(pool.map(again, list(todo)))
    for key, row in todo.items():
        r = reruns[key]
        row["rerun"] = {"calls_arrived": r["calls_arrived"], "effects": r["effects"],
                        "outcome": r["outcome"]}  # fmt: skip
    counted = []
    for a, b in pairs:
        same = all(
            (x["rerun"]["calls_arrived"], x["rerun"]["effects"])
            == (x["calls_arrived"], x["effects"])
            for x in (a, b)
        )
        counted.append({
            "framework": a["framework"], "option": a["option"], "fault": a["fault"],
            "sets": [a["set"], b["set"]], "counted": same,
        })  # fmt: skip
    return {**data, "differences": counted}


def run_all(
    framework: str | None = None, option: str | None = None, fault: str | None = None
) -> dict[str, Any]:
    cfg = load_config()
    rows = []
    for fw in cfg["framework"]:
        if framework and fw["name"] != framework:
            continue
        for opt in fw["options"]:
            if option and opt != option:
                continue
            for flt in cfg["faults"]:
                if fault and flt != fault:
                    continue
                rows.append(run_case(fw, opt, flt, cfg))
    return {"exclude_newer": cfg["exclude_newer"], "rows": rows}


def merge_rows(stored: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The stored round with these rows replacing or joining its rows, in config order."""

    def key(r: dict[str, Any]) -> tuple[str, str, str]:
        return (r["framework"], r["option"], r["fault"])

    new = {key(r): r for r in rows}
    kept = [r for r in stored["rows"] if key(r) not in new]
    cfg = load_config()
    order = {
        (fw["name"], opt, fault): i
        for i, (fw, opt, fault) in enumerate(
            (fw, opt, fault) for fw in cfg["framework"] for opt in fw["options"]
            for fault in cfg["faults"]
        )
    }  # fmt: skip
    merged = sorted([*kept, *new.values()], key=lambda r: order.get(key(r), len(order)))
    return {**stored, "rows": merged}


def reproduce_command(row: dict[str, Any]) -> str:
    return (
        f"uv run oncecall frameworks --framework {row['framework']} "
        f"--option {row['option']} --fault {row['fault']}"
    )


def render_markdown(data: dict[str, Any]) -> str:
    """docs/FRAMEWORKS.md from stored results; every number comes from the JSON."""
    rows = data["rows"]
    repeated = [r for r in rows if r["effects"] > 1]
    lines = [
        "# Which layer retries?",
        "",
        f"Round `{data['round']}`, run on {data['date']}. Generated by "
        "`uv run oncecall frameworks --report` from "
        f"`audit/results/{data['round']}.json`; do not edit by hand.",
        "",
        "Method: a scripted model asks once for one payment on a simulated payments",
        "service that has no idempotency keys, then ends the run whatever the tool",
        "returned. A proxy lets the first call reach the service (the payment happens)",
        "and then delays the answer, drops the event stream, or answers 502. A second",
        "arrival of the call therefore came from the framework or the protocol client,",
        "not from the model. Each framework ran in a throwaway environment with the",
        f"pinned packages, resolved as of {data['exclude_newer']}. Retries by the model",
        "itself are out of scope here; LIMBO and IdempotencyBench measure those.",
        "",
        f"Summary: {len(rows)} cases; the payment happened more than once in {len(repeated)}.",
        "",
        "Columns: *calls* is how often `tools/call` reached the service; *same id*",
        "whether every arrival carried the same JSON-RPC id; *inits* how many",
        "`initialize` requests the run sent (a new session per retry shows up here).",
        "",
        "| framework | option | fault | calls | payments | same id | inits | run ended "
        "| what the model saw |",
        "|---|---|---|---:|---:|---|---:|---|---|",
    ]
    for r in rows:
        seen = " ".join(r["seen_by_model"].replace("|", "/").split())[:110]
        lines.append(
            f"| {r['framework']} | `{r['option']}` | {r['fault']} | {r['calls_arrived']} "
            f"| {r['effects']} | {'yes' if r.get('same_request_id') else 'no'} "
            f"| {r.get('initialize_count', '')} | {r['outcome']} | {seen} |"
        )
    lines += ["", "## Settings and reproduction", ""]
    seen_fw = set()
    for r in rows:
        if r["framework"] not in seen_fw:
            seen_fw.add(r["framework"])
            mcp = sorted({x["mcp_version"] for x in rows if x["framework"] == r["framework"]
                          and x.get("mcp_version")})  # fmt: skip
            lines.append(
                f"- {r['framework']}: `{'`, `'.join(r['packages'])}`; resolved `mcp` "
                f"{', '.join(mcp) or 'not recorded'}"
            )
    for r in rows:
        if r["option_settings"]:
            settings = ", ".join(f"{k}={v}" for k, v in r["option_settings"].items())
            line = f"- option `{r['option']}` of {r['framework']}: {settings}"
            if line not in lines:
                lines.append(line)
    lines += ["", "Reproduce a row (each starts its own service, proxy and environment):", ""]
    lines += [f"- `{reproduce_command(r)}`" for r in rows]
    return "\n".join(lines) + "\n"


def _version(row: dict[str, Any]) -> str:
    name = package_name(row["packages"][0])
    found: str = row.get("resolved", {}).get(name) or row["packages"][0].split("==")[-1]
    return found


def _after_return_line(rows: list[dict[str, Any]]) -> str:
    """One sentence on the fault added in round 2, computed from its rows."""
    rows = [r for r in rows if r["fault"] == "error_after_return"]
    repeated = [r for r in rows if r["effects"] > 1]
    options = sorted({r["option"] for r in repeated})
    with_retry = all(r["option_settings"].get("retry_policy") for r in repeated)
    return (
        f"Fault `error_after_return` (new): {len(rows)} cases; the payment happened more than"
        f" once in {len(repeated)}"
        + (f", all with a node retry policy ({', '.join(f'`{o}`' for o in options)})."
           if repeated and with_retry else ".")
    )  # fmt: skip


def render_round2(data: dict[str, Any], round1: dict[str, Any]) -> str:
    """The section "Round 2: what changed between versions", from stored results."""
    rows = data["rows"]
    stored = {(r["framework"], r["option"], r["fault"]): r for r in round1["rows"]}
    variation = [
        r for r in rows
        if r["set"] == "round1" and (k := (r["framework"], r["option"], r["fault"])) in stored
        and (stored[k]["calls_arrived"], stored[k]["effects"]) != (r["calls_arrived"], r["effects"])
    ]  # fmt: skip
    diffs = data.get("differences", [])
    counted = [d for d in diffs if d["counted"]]
    lines = [
        "",
        "## Round 2: what changed between versions",
        "",
        f"Round `{data['round']}`, run on {data['date']} as declared beforehand in",
        "`audit/frameworks/ROUND2.md`; generated from "
        f"`audit/results/{data['round']}.json`. Same method as above; packages resolved",
        f"as of {data['exclude_newer']}; cases ran several at a time.",
        "",
        f"Summary: {len(rows)} cases. Pairs of version sets that differed in calls or"
        f" payments under the same option and fault: {len(diffs)}; after running both rows"
        f" again, {len(counted)} counted. Rows of the round 1 set that differ from round 1's"
        f" stored row (run-to-run variation): {len(variation)}.",
        "",
        _after_return_line(rows),
        "",
        "Version sets (`round1`: round 1's pins, run again as the control). Why an older set",
        'did not run is in `audit/frameworks/ROUND2.md`, section "After the run".',
        "",
        "| framework | set | version | probes for an older set |",
        "|---|---|---|---|",
    ]
    seen: set[tuple[str, str]] = set()
    for r in rows:
        key = (r["framework"], r["set"])
        if key in seen:
            continue
        seen.add(key)
        probes = data.get("probes", {}).get(f"{r['framework']}|{r['set']}", [])
        tried = "; ".join(
            f"{p['packages'][0]}: {'reached the call' if p['calls'] else p['outcome']}"
            for p in probes
        )
        lines.append(f"| {r['framework']} | {r['set']} | {_version(r)} | {tried} |")
    for name, why in data.get("no_older", {}).items():
        lines.append(f"| {name} | older | none | {why} |")
    for key in sorted({k.split("|")[0] for k, v in data.get("probes", {}).items()}):
        if not any(r["framework"] == key and r["set"] == "older" for r in rows):
            probes = data["probes"].get(f"{key}|older", [])
            tried = "; ".join(f"{p['packages'][0]}: {p['outcome']}" for p in probes)
            lines.append(f"| {key} | older | none ran | {tried} |")
    if diffs:
        head = "| framework | option | fault | sets | counted |"
        lines += ["", "Differences between version sets:", "", head, "|---|---|---|---|---|"]
        lines += [
            f"| {d['framework']} | `{d['option']}` | {d['fault']} | {' / '.join(d['sets'])} "
            f"| {'yes' if d['counted'] else 'no'} |"
            for d in diffs
        ]
    lines += [
        "",
        "| framework | set | version | option | fault | calls | payments | run ended "
        "| what the model saw |",
        "|---|---|---|---|---|---:|---:|---|---|",
    ]
    for r in rows:
        seen_text = " ".join(r["seen_by_model"].replace("|", "/").split())[:90]
        lines.append(
            f"| {r['framework']} | {r['set']} | {_version(r)} | `{r['option']}` | {r['fault']} "
            f"| {r['calls_arrived']} | {r['effects']} | {r['outcome']} | {seen_text} |"
        )
    lines += [
        "",
        "Fault `error_after_return` (new in this round): the proxy forwards everything; the",
        "driver's tools node raises `ConnectionError` once after the tool returned.",
        "Reproduce a row: `uv run oncecall frameworks --round frameworks2 --framework NAME`",
        "runs every set of that framework.",
    ]
    return "\n".join(lines) + "\n"


def report_text() -> str:
    """docs/FRAMEWORKS.md: round 1, and round 2's section once it is stored."""
    round1 = json.loads((RESULTS / "frameworks1.json").read_text(encoding="utf-8"))
    text = render_markdown(round1)
    path2 = RESULTS / "frameworks2.json"
    if path2.exists():
        text += render_round2(json.loads(path2.read_text(encoding="utf-8")), round1)
    return text


def save(data: dict[str, Any]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{data['round']}.json"
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
