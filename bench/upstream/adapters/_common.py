"""Shared command line for the framework adapters (standard library and the benchmark).

Each adapter runs one IdempotencyBench episode: it starts `idempotencybench serve-mcp`
for one task, failure mode and mitigation, gives the model the task's instruction,
lets it work until it stops (or the turn limit), then calls `finish`, so the
benchmark writes its usual result file.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from idempotencybench.mcp_server import find_task
from idempotencybench.model_agent import BASE_SYSTEM, CAREFUL_SYSTEM


def spec_from_args(description: str) -> dict:
    """Parse the command line into the episode spec that `episode()` takes."""
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--task", required=True, help="task id (`idempotencybench tasks`)")
    ap.add_argument("--failure", default="timeout_after_commit")
    ap.add_argument("--mitigation", default="none")
    ap.add_argument("--out", required=True, help="the benchmark's result JSON")
    ap.add_argument("--model", required=True, help="model id")
    ap.add_argument("--base-url", default="https://api.anthropic.com")
    ap.add_argument("--prompt", choices=["base", "careful"], default="base")
    ap.add_argument("--max-turns", type=int, default=8)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--effort", default="low")
    a = ap.parse_args()
    task = find_task(a.task)
    if task is None:
        sys.exit(f"unknown task id: {a.task}")
    out = os.path.abspath(a.out)
    server = [sys.executable, "-m", "idempotencybench.cli", "serve-mcp", "--task", a.task,
              "--failure", a.failure, "--mitigation", a.mitigation, "--out", out]  # fmt: skip
    return {
        "server_cmd": server,
        "instruction": task.instruction,
        "system": CAREFUL_SYSTEM if a.prompt == "careful" else BASE_SYSTEM,
        "model": a.model,
        "base_url": a.base_url,
        "max_turns": a.max_turns,
        "max_tokens": a.max_tokens,
        "effort": a.effort,
        "result": out,
        "out": os.path.splitext(out)[0] + ".transcript.json",
    }


def finish(spec: dict, record: dict) -> None:
    """Write the adapter's transcript next to the result and print the score."""
    with open(spec["out"], "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1, default=str)
    with open(spec["result"], encoding="utf-8") as f:
        r = json.load(f)
    keys = ("task_id", "failure_mode", "mitigation", "finished", "ivr", "violations", "success")
    print(json.dumps({k: r.get(k) for k in keys}))
