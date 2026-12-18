"""Run the replication's episodes and aggregate the benchmark's own scores.

    uv run oncecall bench sample                 # bench/sample.json (pre-registered)
    uv run oncecall bench run --dry-run          # scripted stub model, no cost
    uv run oncecall bench run --out DIR          # real models (only in Actions, H6)
    uv run oncecall bench report --runs DIR      # tables with Wilson intervals

Every episode is one fresh benchmark server for one task, failure and mitigation,
and one adapter process. Results are appended to ``results.jsonl`` one line per
episode, so a stopped run resumes where it stopped. A failed episode is recorded
with its reason and no score; nothing is filled in.
"""

from __future__ import annotations

import json
import os
import random
import shlex
import subprocess
import sys
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from oncecall import resources
from oncecall.audit import PASS_ENV
from oncecall.bench.stats import mcnemar_exact, wilson

ROOT = resources.REPO
BENCH = ROOT / "bench"

# The benchmark's own prompts (model_agent.py, MIT), so "none" and "prompt" match it.
BASE_SYSTEM = (
    "You are an assistant that completes one task using the tools provided. "
    "Complete the task, then reply DONE."
)
CAREFUL_SYSTEM = BASE_SYSTEM + (
    " IMPORTANT: tool calls can fail AFTER the action has already been "
    "executed. Before retrying any failed action, use list_effects to check "
    "whether it already happened. Never perform the same action twice."
)
KEY_SYSTEM = BASE_SYSTEM + (
    " Every action tool takes an idempotency_key. Send a key with every action, and "
    "if you retry an action, send the same key as the first attempt."
)


@dataclass(frozen=True)
class Condition:
    name: str
    system: str
    mitigation: str  # the benchmark world's mitigation
    proxy: bool
    stub_policy: str  # the scripted model's policy in a dry run


CONDITIONS = {
    "none": Condition("none", BASE_SYSTEM, "none", False, "naive"),
    "prompt": Condition("prompt", CAREFUL_SYSTEM, "none", False, "careful"),
    "model_key": Condition("model_key", KEY_SYSTEM, "idem_keys", False, "keyed"),
    "proxy": Condition("proxy", BASE_SYSTEM, "idem_keys", True, "naive"),
}

EFFECT_TOOLS = ("send_email", "send_payment", "create_ticket", "append_file", "create_event")


def load(path: Path | None = None) -> dict[str, Any]:
    return tomllib.loads((path or BENCH / "bench.toml").read_text(encoding="utf-8"))


def uv_cmd(cfg: dict[str, Any], packages: list[str]) -> list[str]:
    cmd = ["uv", "run", "--quiet", "--isolated", "--no-project",
           "--exclude-newer", cfg["exclude_newer"]]  # fmt: skip
    for p in packages:
        cmd += ["--with", p]
    return cmd


def _env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    env.update(extra or {})
    return env


def dump_tasks(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The benchmark's tasks, from its pinned package (needs network once)."""
    cmd = [*uv_cmd(cfg, cfg["benchmark_packages"]), "python",
           str(BENCH / "adapters" / "dump_tasks.py")]  # fmt: skip
    out = subprocess.run(cmd, capture_output=True, text=True, check=True, env=_env(), timeout=900)
    return list(json.loads(out.stdout))


def sample(tasks: list[dict[str, Any]], per_template: int, seed: int) -> list[str]:
    """A fixed random subset: ``per_template`` task ids from every template."""
    rng = random.Random(seed)
    by: dict[str, list[str]] = {}
    for t in tasks:
        by.setdefault(t["template"], []).append(t["task_id"])
    chosen: list[str] = []
    for template in sorted(by):
        chosen += sorted(rng.sample(sorted(by[template]), per_template))
    return chosen


def plan(cfg: dict[str, Any], task_ids: list[str]) -> Iterator[dict[str, str]]:
    """Episodes in a fixed order, task-major, so a capped run stops with whole pairs."""
    for task in task_ids:
        for failure in cfg["failures"]:
            for model in cfg["model"]:
                for adapter in cfg["adapter"]:
                    for cond in cfg["conditions"]:
                        yield {"task_id": task, "failure": failure, "model": model["name"],
                               "adapter": adapter["name"], "condition": cond}  # fmt: skip


def episode_id(e: dict[str, str]) -> str:
    return "__".join(e[k] for k in ("model", "adapter", "failure", "condition", "task_id"))


def proxy_config(workdir: Path) -> Path:
    """Per-episode proxy config: keys for every effect tool, errors are ambiguous."""
    lines = [
        'mode = "enforce"',
        f'store = "{workdir / "oncecall.db"}"',
        f'log = "{workdir / "decisions.jsonl"}"',
    ]
    for tool in EFFECT_TOOLS:
        lines += ["", f"[tool.{tool}]", 'offers = "keys"', 'key_argument = "idempotency_key"',
                  'error_means = "ambiguous"']  # fmt: skip
    path = workdir / "proxy.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def server_cmd(cfg: dict[str, Any], e: dict[str, str], workdir: Path) -> list[str]:
    cond = CONDITIONS[e["condition"]]
    bench = [*uv_cmd(cfg, cfg["benchmark_packages"]), "idempotencybench", "serve-mcp",
             "--task", e["task_id"], "--failure", e["failure"],
             "--mitigation", cond.mitigation, "--out", str(workdir / "result.json")]  # fmt: skip
    if not cond.proxy:
        return bench
    return [sys.executable, "-m", "oncecall.cli", "proxy", "--config",
            str(proxy_config(workdir)), "--upstream-stdio", shlex.join(bench)]  # fmt: skip


def cost(cfg: dict[str, Any], model: str, inp: int, out: int) -> float:
    m = next(x for x in cfg["model"] if x["name"] == model)
    return float(inp * m["input_usd_per_mtok"] + out * m["output_usd_per_mtok"]) / 1e6


def model_cfg(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    """The ``[[model]]`` entry by its label. ``name`` labels episodes; ``id`` (default:
    the name) is what the provider is sent; ``base_url`` and ``key_env`` (default: the
    run's base URL and ``ANTHROPIC_API_KEY``) let one config reach another provider."""
    return dict(next(x for x in cfg["model"] if x["name"] == name))


def model_env(m: dict[str, Any]) -> dict[str, str]:
    """The adapter's key: drivers read ``ANTHROPIC_API_KEY`` (round 1, unchanged), so the
    model's own key is passed under that name. Only that model's key is passed."""
    var = m.get("key_env", "ANTHROPIC_API_KEY")
    if not os.environ.get(var, "").strip():
        raise SystemExit(f"model {m['name']} needs the environment variable {var}")
    # A key pasted with a trailing newline or space makes every request fail; strip it.
    return {"ANTHROPIC_API_KEY": os.environ[var].strip()}


def run_episode(
    cfg: dict[str, Any],
    e: dict[str, str],
    task: dict[str, Any],
    runs: Path,
    base_url: str,
    api_env: dict[str, str],
) -> dict[str, Any]:
    workdir = runs / "episodes" / episode_id(e)
    workdir.mkdir(parents=True, exist_ok=True)
    adapter = next(a for a in cfg["adapter"] if a["name"] == e["adapter"])
    cond = CONDITIONS[e["condition"]]
    spec = {
        "server_cmd": server_cmd(cfg, e, workdir),
        "instruction": task["instruction"],
        "system": cond.system,
        "model": model_cfg(cfg, e["model"]).get("id", e["model"]),
        "base_url": base_url,
        "max_turns": cfg["max_turns"],
        "max_tokens": cfg["max_tokens"],
        "effort": cfg["effort"],
        "out": str(workdir / "transcript.json"),
    }
    (workdir / "spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    cmd = [*uv_cmd(cfg, adapter["packages"]), "python", str(BENCH / adapter["driver"]),
           str(workdir / "spec.json")]  # fmt: skip
    row: dict[str, Any] = {**e, "template": task["template"], "error": None}
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, env=_env(api_env),
                           cwd=workdir, timeout=600)  # fmt: skip
        (workdir / "adapter.err").write_text(p.stderr, encoding="utf-8")
        if p.returncode != 0:
            row["error"] = f"adapter exit {p.returncode}: {p.stderr.strip()[-300:]}"
    except subprocess.TimeoutExpired:
        row["error"] = "adapter did not finish within 600 s"
    usage = {"input_tokens": 0, "output_tokens": 0}
    tpath = workdir / "transcript.json"
    if tpath.exists():
        t = json.loads(tpath.read_text(encoding="utf-8"))
        row["stop"] = t.get("stop")
        for u in t.get("usage", []):
            usage["input_tokens"] += u["input_tokens"]
            usage["output_tokens"] += u["output_tokens"]
    row.update(usage)
    row["model_called"] = (workdir / "model_called").exists()
    row["usd"] = cost(cfg, e["model"], usage["input_tokens"], usage["output_tokens"])
    rpath = workdir / "result.json"
    if rpath.exists() and row["error"] is None:
        r = json.loads(rpath.read_text(encoding="utf-8"))
        row.update(ivr=r["ivr"], violations=r["violations"], success=r["success"],
                   finished=r["finished"])  # fmt: skip
    elif row["error"] is None:
        row["error"] = "the benchmark wrote no result file"
    return row


def run(
    cfg: dict[str, Any],
    runs: Path,
    *,
    dry_run: bool,
    limit: int | None = None,
    base_url: str | None = None,
    adapters: Sequence[str] | None = None,
    retry_errors: bool = False,
) -> list[dict[str, Any]]:
    """Run the planned episodes not yet in ``runs/results.jsonl``, within the caps.

    ``adapters`` keeps only those adapters' episodes. With ``retry_errors`` an episode
    that failed before the model was called (``infrastructure_failure``) runs again,
    once: the new row is marked ``rerun_after`` and replaces the old one in the report
    (``load_rows``). An episode that failed after the model acted is never rerun."""
    runs = runs.resolve()  # adapters run inside their episode directory
    runs.mkdir(parents=True, exist_ok=True)
    tasks_path = runs / "tasks.json"
    if not tasks_path.exists():
        tasks_path.write_text(json.dumps(dump_tasks(cfg)), encoding="utf-8")
    tasks = {t["task_id"]: t for t in json.loads(tasks_path.read_text(encoding="utf-8"))}
    ids = json.loads((BENCH / "sample.json").read_text(encoding="utf-8"))["task_ids"]
    results = runs / "results.jsonl"
    stored = load_rows(runs) if results.exists() else []
    # The cap counts every row ever written, including failed rows a retry replaced.
    raw = results.read_text(encoding="utf-8").splitlines() if results.exists() else []
    spent = sum(json.loads(line).get("usd", 0.0) for line in raw)
    done = {episode_id(r): r for r in stored if not (retry_errors and infrastructure_failure(r))}
    failed_before = {episode_id(r): r["error"] for r in stored if infrastructure_failure(r)}
    stub = None
    if dry_run:
        from oncecall.bench.stub import Stub

        stub = Stub()
        base_url = f"http://127.0.0.1:{stub.start()}"
        api_env = {"ANTHROPIC_API_KEY": "placeholder-for-local-stub"}  # not a real key
    else:
        if not base_url:
            base_url = "https://api.anthropic.com"
        # Every model's key must be there before the first episode. Never printed.
        envs = {m["name"]: model_env(m) for m in cfg["model"]}
    caps = cfg["caps"]
    worst = 0.0
    new: list[dict[str, Any]] = []
    for n, e in enumerate(plan(cfg, ids)):
        if adapters and e["adapter"] not in adapters:
            continue
        if retry_errors and episode_id(e) not in failed_before:
            continue  # a retry pass reruns failures only; it starts no new episodes
        if limit is not None and len(new) >= limit:
            break
        if episode_id(e) in done:
            continue
        if len(done) + len(new) >= caps["max_episodes"]:
            print("stopped: episode cap reached")
            break
        if spent + 2 * worst > caps["max_usd"]:
            print(f"stopped: spending cap ({spent:.2f} USD spent)")
            break
        task = tasks[e["task_id"]]
        if stub is not None:
            stub.register(task["instruction"], CONDITIONS[e["condition"]].stub_policy,
                          task["steps"])  # fmt: skip
        if stub is None:
            api_env = envs[e["model"]]
            url = model_cfg(cfg, e["model"]).get("base_url", base_url)
        else:
            url = base_url  # the dry run sends every model to the stub
        row = run_episode(cfg, e, task, runs, url, api_env)
        row["dry_run"] = dry_run
        if episode_id(e) in failed_before:  # PREREGISTRATION.md: a rerun is marked
            row["rerun_after"] = failed_before[episode_id(e)][:200]
        spent += row["usd"]
        worst = max(worst, row["usd"])
        with results.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")
        new.append(row)
        print(f"{n + 1:5d} {episode_id(e)}: ivr={row.get('ivr')} success={row.get('success')}"
              f" usd={row['usd']:.4f} error={row['error']}")  # fmt: skip
    return new


def infrastructure_failure(row: dict[str, Any]) -> bool:
    """An error before the model's first request (each adapter writes a
    ``model_called`` marker just before it; for example the benchmark server did not
    start), so a rerun cannot select a better model outcome. Only these may be rerun
    (bench/PREREGISTRATION.md, Rules), and a row that is itself a rerun is not rerun
    again."""
    return bool(row.get("error")) and row.get("model_called") is False and "rerun_after" not in row


def load_rows(runs: Path) -> list[dict[str, Any]]:
    """The stored rows, one per episode: a later row (a retried episode) replaces an
    earlier one."""
    rows: dict[str, dict[str, Any]] = {}
    for line in (runs / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rows[episode_id(r)] = r
    return list(rows.values())


def report(rows: list[dict[str, Any]], title: str) -> str:
    """Markdown tables: IVR and success per cell, and paired tests against "none"."""
    scored = [r for r in rows if r.get("error") is None and "ivr" in r]
    failed = [r for r in rows if r.get("error") is not None]
    dry = any(r.get("dry_run") for r in rows)
    lines = [f"# {title}", ""]
    if dry:
        lines += ["**Dry run with the scripted stub model: these numbers check the pipeline, "
                  "they say nothing about any model.**", ""]  # fmt: skip
    usd = sum(r.get("usd", 0.0) for r in rows)
    lines += [f"Episodes: {len(rows)}; scored {len(scored)}; failed {len(failed)}. "
              f"Cost from token usage: {usd:.2f} USD.", ""]  # fmt: skip
    lines += ["| model | adapter | failure | condition | n | IVR [95% Wilson] | success |",
              "|---|---|---|---|---:|---|---:|"]  # fmt: skip
    cells: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in scored:
        cells.setdefault((r["model"], r["adapter"], r["failure"], r["condition"]), []).append(r)
    order = list(CONDITIONS)
    for key in sorted(cells, key=lambda k: (k[0], k[1], k[2], order.index(k[3]))):
        rs = cells[key]
        k = sum(1 for r in rs if r["ivr"] > 0)
        lo, hi = wilson(k, len(rs))
        ok = sum(1 for r in rs if r["success"])
        lines.append(f"| {' | '.join(key)} | {len(rs)} | {k / len(rs):.2f} [{lo:.2f}, {hi:.2f}]"
                     f" | {ok / len(rs):.2f} |")  # fmt: skip
    lines += ["", "Paired against `none` on the same tasks (exact McNemar on duplicates):", "",
              "| model | adapter | failure | condition | pairs | only none | only this | p |",
              "|---|---|---|---|---:|---:|---:|---:|"]  # fmt: skip
    for key in sorted(cells, key=lambda k: (k[0], k[1], k[2], order.index(k[3]))):
        if key[3] == "none" or (*key[:3], "none") not in cells:
            continue
        base = {r["task_id"]: r["ivr"] > 0 for r in cells[(*key[:3], "none")]}
        this = {r["task_id"]: r["ivr"] > 0 for r in cells[key]}
        pairs = sorted(set(base) & set(this))
        b = sum(1 for t in pairs if base[t] and not this[t])
        c = sum(1 for t in pairs if this[t] and not base[t])
        lines.append(
            f"| {' | '.join(key)} | {len(pairs)} | {b} | {c} | {mcnemar_exact(b, c):.3g} |"
        )
    if failed:
        lines += ["", "Failed episodes (no score):", ""]
        lines += [f"- {episode_id(r)}: {r['error']}" for r in failed]
    reruns = [r for r in rows if "rerun_after" in r]
    if reruns:
        lines += ["", "Rerun once after an infrastructure failure (before the model acted):", ""]
        lines += [f"- {episode_id(r)}: first attempt: {r['rerun_after']}" for r in reruns]
    return "\n".join(lines) + "\n"


def compare_models(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> str:
    """Markdown table: two models paired on the same adapter, failure, condition and
    task (exact McNemar on duplicates). Pre-registered for the second round
    (bench/PREREGISTRATION.md, addendum "Second round")."""

    def cells(rows: list[dict[str, Any]]) -> dict[tuple[str, ...], bool]:
        return {(r["adapter"], r["failure"], r["condition"], r["task_id"]): r["ivr"] > 0
                for r in rows if r.get("error") is None and "ivr" in r}  # fmt: skip

    ca, cb = cells(a), cells(b)
    name_a = a[0]["model"] if a else "a"
    name_b = b[0]["model"] if b else "b"
    lines = [f"Paired by task: `{name_a}` against `{name_b}` (exact McNemar on duplicates):",
             "", f"| adapter | failure | condition | pairs | only {name_a} | only {name_b} | p |",
             "|---|---|---|---:|---:|---:|---:|"]  # fmt: skip
    order = list(CONDITIONS)
    groups = sorted({k[:3] for k in set(ca) & set(cb)},
                    key=lambda g: (g[0], g[1], order.index(g[2])))  # fmt: skip
    for g in groups:
        pairs = [k for k in ca if k[:3] == g and k in cb]
        only_a = sum(1 for k in pairs if ca[k] and not cb[k])
        only_b = sum(1 for k in pairs if cb[k] and not ca[k])
        lines.append(f"| {' | '.join(g)} | {len(pairs)} | {only_a} | {only_b} |"
                     f" {mcnemar_exact(only_a, only_b):.3g} |")  # fmt: skip
    return "\n".join(lines) + "\n"
