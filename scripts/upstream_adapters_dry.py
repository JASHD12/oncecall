"""Dry run of the standalone IdempotencyBench adapters (bench/upstream/adapters).

    uv run python scripts/upstream_adapters_dry.py

Each adapter runs in a fresh throwaway environment with only the pinned benchmark and
its own requirements file, as a benchmark maintainer would install it, against the
scripted stand-in model (oncecall.bench.stub; no API cost). The stub resends a failed
call once ("naive"), so with no mitigation every adapter must show the duplicate, and
with the benchmark's idempotency keys and a keyed stub it must not. Needs network once
to build the environments.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from oncecall.bench import runner
from oncecall.bench.stub import Stub

ROOT = Path(__file__).resolve().parent.parent
ADAPTERS = ROOT / "bench" / "upstream" / "adapters"
CASES = [  # (stub policy, benchmark mitigation, duplicate expected)
    ("naive", "none", True),
    ("keyed", "idem_keys", False),
]
SCRIPTS = {
    "plain": "plain.py",
    "langgraph": "langgraph_agent.py",
    "openai-agents": "openai_agents.py",
}


def main() -> int:
    cfg = runner.load()
    bench_pkg = next(p for p in cfg["benchmark_packages"] if p.startswith("idempotencybench"))
    tasks = {t["task_id"]: t for t in runner.dump_tasks(cfg)}
    task_id = next(t for t in json.loads((ROOT / "bench" / "sample.json").read_text())["task_ids"]
                   if t.startswith("payments-"))  # fmt: skip
    task = tasks[task_id]
    stub = Stub()
    base_url = f"http://127.0.0.1:{stub.start()}"
    env = {**os.environ, "ANTHROPIC_API_KEY": "placeholder-for-local-stub"}  # not a real key
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, script in SCRIPTS.items():
            for policy, mitigation, expect_dup in CASES:
                stub.register(task["instruction"], policy, task["steps"])
                out = Path(tmp) / f"{name}-{mitigation}.json"
                cmd = ["uv", "run", "--quiet", "--isolated", "--no-project",
                       "--exclude-newer", cfg["exclude_newer"], "--with", bench_pkg,
                       "--with-requirements", str(ADAPTERS / "requirements" / f"{name}.txt"),
                       "python", str(ADAPTERS / script), "--task", task_id,
                       "--failure", "timeout_after_commit", "--mitigation", mitigation,
                       "--out", str(out), "--model", "claude-haiku-5-5",
                       "--base-url", base_url]  # fmt: skip
                p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
                ok = p.returncode == 0 and out.exists()
                result = json.loads(out.read_text()) if out.exists() else {}
                dup = (result.get("ivr") or 0) > 0
                ok = ok and result.get("finished") is True and dup == expect_dup
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {name:14} {mitigation:10} stub={policy:6} "
                      f"ivr={result.get('ivr')} success={result.get('success')}")  # fmt: skip
                if not ok:
                    print(p.stderr[-1500:], file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
