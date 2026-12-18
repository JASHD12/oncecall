"""The five hard cases (PLAN.md B4.3), each call in its own process.

1. ``concurrent``: two callers, one key, at the same moment.
2. ``killed``: the process is killed after the effect and before the library records
   it; a new process retries (after the library's take-over wait).
3. ``store_down``: the library's store is unreachable for one call; then a retry.
4. ``other_args``: the same key with different arguments.
5. ``expired``: a retry after the library's record has expired.

Effects are counted from the tool's ground truth, never from what a call returned.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from oncecall import resources
from oncecall.harness.adapters import load
from oncecall.harness.tool import KILLED, Tool, effects

CASES = ("concurrent", "killed", "store_down", "other_args", "expired")


@dataclass
class CaseResult:
    adapter: str
    setting: str
    case: str
    effects: int
    verdict: str  # safe | repeats | silent_replay | error
    calls: list[str] = field(default_factory=list)  # what each call returned, in order
    setting_note: str = ""  # what the setting means, from the adapter

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def child(argv: list[str] | None = None) -> int:
    """One protected call in this process; prints one JSON line."""
    p = argparse.ArgumentParser()
    p.add_argument("--adapter", required=True)
    p.add_argument("--setting", required=True)
    p.add_argument("--workdir", type=Path, required=True)
    p.add_argument("--args", required=True)
    p.add_argument("--crash", action="store_true")
    p.add_argument("--store-down", action="store_true")
    p.add_argument("--delay", type=float, default=0.0)
    p.add_argument("--barrier", type=Path, help="signal ready here, then wait for 'go'")
    a = p.parse_args(argv)
    adapter = load(a.adapter)
    tool = Tool(a.workdir, adapter.tool_mode(a.setting), a.delay, a.crash)
    args = json.loads(a.args)
    if a.barrier is not None:  # concurrent case: start together once both are loaded
        (a.barrier / f"ready-{os.getpid()}").touch()
        while not (a.barrier / "go").exists():
            time.sleep(0.0005)
    try:
        response = adapter.call(tool, a.workdir, a.setting, args["invoice_id"], args,
                                a.store_down)  # fmt: skip
        out = {"outcome": "ok", "response": response}
    except Exception as exc:
        out = {"outcome": "refused", "error": f"{type(exc).__name__}: {exc}"[:300]}
    print(json.dumps(out, default=str), flush=True)
    return 0


def _spawn(adapter: str, setting: str, workdir: Path, args: dict[str, Any],
           **opts: Any) -> subprocess.Popen[str]:  # fmt: skip
    cmd = [sys.executable, "-m", "oncecall.harness.cases", "--adapter", adapter,
           "--setting", setting, "--workdir", str(workdir), "--args", json.dumps(args)]  # fmt: skip
    if opts.get("crash"):
        cmd.append("--crash")
    if opts.get("store_down"):
        cmd.append("--store-down")
    for name in ("delay", "barrier"):
        if opts.get(name):
            cmd += [f"--{name}", str(opts[name])]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _release(barrier: Path, procs: list[subprocess.Popen[str]], limit: float = 60.0) -> None:
    """Start the concurrent callers together: wait until every process has loaded its
    library and said it is ready (or has exited), then let them all go at once. A fixed
    start time was not enough: on a slow runner one process could start late and the
    two calls no longer overlapped."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        ready = len(list(barrier.glob("ready-*")))
        if ready + sum(1 for p in procs if p.poll() is not None) >= len(procs):
            break
        time.sleep(0.005)
    (barrier / "go").touch()


#: A call still blocked after this long is stopped and recorded as "no answer".
CALL_LIMIT = 60.0


def _wait(proc: subprocess.Popen[str]) -> str:
    try:
        out, err = proc.communicate(timeout=CALL_LIMIT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return f"no answer within {CALL_LIMIT:.0f} s (stopped)"
    if proc.returncode == KILLED:
        return "killed"
    if proc.returncode != 0:
        return f"crashed: {err.strip().splitlines()[-1][:200] if err.strip() else proc.returncode}"
    line = json.loads(out.strip().splitlines()[-1])
    return "ok" if line["outcome"] == "ok" else f"refused: {line['error']}"


def run_case(adapter_spec: str, setting: str, case: str) -> CaseResult:
    """Run one case in a fresh directory and judge it from the ground truth."""
    adapter = load(adapter_spec)
    a1 = {"invoice_id": "inv-1", "amount_cents": 100}
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)

        def call(args: dict[str, Any] = a1, **opts: Any) -> str:
            return _wait(_spawn(adapter_spec, setting, wd, args, **opts))

        prepare = getattr(adapter, "prepare", None)
        if prepare is not None:  # optional: fresh back end for this case
            prepare(wd, setting)
        calls: list[str] = []
        if case == "concurrent":
            barrier = wd / "barrier"
            barrier.mkdir()
            procs = [_spawn(adapter_spec, setting, wd, a1, delay=0.3, barrier=barrier)
                     for _ in range(2)]  # fmt: skip
            _release(barrier, procs)
            calls = [_wait(p) for p in procs]
        elif case == "killed":
            calls.append(call(crash=True))
            time.sleep(adapter.takeover_wait(setting))
            calls.append(call())
        elif case == "store_down":
            calls.append(call(store_down=True))
            calls.append(call())
        elif case == "other_args":
            calls.append(call())
            calls.append(call({"invoice_id": "inv-1", "amount_cents": 999}))
        elif case == "expired":
            calls.append(call())
            adapter.expire(wd, setting)
            calls.append(call())
        else:
            raise ValueError(f"unknown case {case!r}")
        n = len(effects(wd, "inv-1"))
    if any(c.startswith("crashed") for c in calls):
        verdict = "error"
    elif n > 1:
        verdict = "repeats"
    elif case == "other_args" and calls[1] == "ok":
        verdict = "silent_replay"  # the second call was told it succeeded, with no effect
    else:
        verdict = "safe"
    return CaseResult(adapter.name, setting, case, n, verdict, calls, adapter.settings[setting])


def run_all(adapter_spec: str, cases: tuple[str, ...] = CASES) -> list[CaseResult]:
    adapter = load(adapter_spec)
    return [run_case(adapter_spec, s, c) for s in adapter.settings for c in cases]


def format_table(results: list[CaseResult]) -> str:
    head = f"{'library':<34}{'setting':<16}" + "".join(f"{c:<15}" for c in CASES)
    rows: dict[tuple[str, str], dict[str, str]] = {}
    for r in results:
        rows.setdefault((r.adapter, r.setting), {})[r.case] = r.verdict
    lines = [head]
    for (name, setting), v in rows.items():
        cells = "".join(f"{v.get(c, '-'):<15}" for c in CASES)
        lines.append(f"{name:<34}{setting:<16}{cells}".rstrip())
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(child())


def render_doc(rows: list[dict[str, Any]], date: str) -> str:
    """docs/LIBRARIES.md from the stored rows."""
    results = [CaseResult(**r) for r in rows]
    proof = [r for r in results if r.adapter.startswith("reference")]
    others = [r for r in results if not r.adapter.startswith("reference")]
    parts = [
        "# Protection libraries on five hard cases",
        "",
        f"Generated {date} by `uv run oncecall libraries ... --out audit/results/libraries.json`",
        "from the stored rows. Method: PLAN.md B4.3, code in `src/oncecall/harness/`.",
        "",
        "Each library wraps the same simulated tool (pays an invoice; ground truth in a",
        "file). Every call runs in its own process, so a kill is a real kill. A verdict",
        "counts effects in the ground truth, never what a call returned:",
        "",
        "- `safe`: at most one effect;",
        "- `repeats`: two effects for one intended payment;",
        "- `silent_replay`: same key, other arguments, and the caller was told it worked;",
        "- `error`: the harness or the library crashed (not a verdict on safety).",
        "",
        "Cases: `concurrent` (two callers, one key, same moment); `killed` (the process",
        "dies after the effect, before the record; a new process retries); `store_down`",
        "(the store is unreachable for one call, then a retry); `other_args` (one key,",
        "other arguments); `expired` (a retry after the record has expired).",
        "",
        "## The harness, proved on the reference and its five seeded bugs",
        "",
        "The reference uses a store with 20 ms latency per operation, like a database",
        "across a network. The correct reference is safe everywhere except `expired`",
        "without keys, a limit DESIGN.md states. Each seeded bug must show somewhere.",
        "",
        "```",
        format_table(proof),
        "```",
        "",
        "## Libraries",
        "",
    ]
    if others:
        parts += ["```", format_table(others), "```", "", "Settings:", ""]
        seen: set[tuple[str, str]] = set()
        for r in others:
            if (r.adapter, r.setting) not in seen:
                seen.add((r.adapter, r.setting))
                parts.append(f"- {r.adapter}, `{r.setting}`: {r.setting_note}")
        parts += ["", "What each call returned is in `audit/results/libraries.json`.", ""]
        notes = resources.REPO / "audit" / "libraries" / "FINDINGS.md"
        if notes.exists():
            parts += [notes.read_text(encoding="utf-8")]
    else:
        parts += ["Not run yet (T054).", ""]
    return "\n".join(parts)
