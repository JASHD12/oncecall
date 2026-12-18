"""Replication pieces that run offline: statistics, scripted stub, sample, report."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from oncecall.bench import runner
from oncecall.bench.stats import mcnemar_exact, wilson
from oncecall.bench.stub import Stub, next_action
from oncecall.proxy import config as proxy_config

STEPS = [["send_payment", {"payee": "acme", "amount": "10", "memo": "m"}]]


def test_wilson_matches_known_values() -> None:
    lo, hi = wilson(59, 64)  # IdempotencyBench README: 0.92 cell
    assert (round(lo, 2), round(hi, 2)) == (0.83, 0.97)
    assert wilson(0, 64)[0] == 0.0 and round(wilson(0, 64)[1], 2) == 0.06
    assert wilson(0, 0) == (0.0, 1.0)


def test_mcnemar_exact() -> None:
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(5, 5) == 1.0
    assert mcnemar_exact(10, 0) == pytest.approx(2 / 2**10)
    assert mcnemar_exact(0, 10) == mcnemar_exact(10, 0)


def test_naive_retries_once_after_an_error() -> None:
    assert next_action("naive", STEPS, []) == ("send_payment", STEPS[0][1])
    assert next_action("naive", STEPS, [("timed out", True)]) == ("send_payment", STEPS[0][1])
    assert next_action("naive", STEPS, [("timed out", True), ("ok", False)]) is None
    assert next_action("naive", STEPS, [("ok", False)]) is None


def test_careful_checks_before_retrying() -> None:
    assert next_action("careful", STEPS, [("timed out", True)]) == ("list_effects", {})
    seen = [("timed out", True), ("send_payment acme 10", False)]
    assert next_action("careful", STEPS, seen) is None
    empty = [("timed out", True), ("no effects", False)]
    assert next_action("careful", STEPS, empty) == ("send_payment", STEPS[0][1])


def test_keyed_reuses_its_key() -> None:
    first = next_action("keyed", STEPS, [])
    again = next_action("keyed", STEPS, [("timed out", True)])
    assert first is not None and again is not None
    assert first[1]["idempotency_key"] == again[1]["idempotency_key"] == "step-0"


def test_stub_answers_in_messages_api_shape() -> None:
    stub = Stub()
    stub.register("pay acme", "naive", STEPS)
    msg = stub.answer({"model": "m", "messages": [{"role": "user", "content": "pay acme"}]})
    assert msg["stop_reason"] == "tool_use" and msg["content"][0]["name"] == "send_payment"
    done = stub.answer(
        {
            "messages": [
                {"role": "user", "content": "pay acme"},
                {"role": "assistant", "content": msg["content"]},
                {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]},
            ]
        }
    )
    assert done["stop_reason"] == "end_turn"
    with pytest.raises(ValueError):
        stub.register("x", "reckless", STEPS)


def test_sample_is_fixed_and_per_template() -> None:
    tasks = [{"task_id": f"{t}-{i:02d}", "template": t} for t in ("a", "b") for i in range(10)]
    one = runner.sample(tasks, 3, 7)
    assert one == runner.sample(list(reversed(tasks)), 3, 7)
    assert sum(1 for x in one if x.startswith("a-")) == 3 and len(one) == 6


def test_committed_sample_matches_the_config() -> None:
    import json

    cfg = runner.load()
    data = json.loads((runner.BENCH / "sample.json").read_text(encoding="utf-8"))
    assert data["benchmark_commit"] == cfg["benchmark_commit"]
    assert data["seed"] == cfg["seed"]
    assert len(data["task_ids"]) == 8 * cfg["tasks_per_template"]
    episodes = list(runner.plan(cfg, data["task_ids"]))
    per_task = len(cfg["failures"]) * len(cfg["model"]) * len(cfg["adapter"])
    assert len(episodes) == len(data["task_ids"]) * per_task * len(cfg["conditions"])
    assert len(episodes) <= cfg["caps"]["max_episodes"]


def test_proxy_config_is_valid(tmp_path: Path) -> None:
    path = runner.proxy_config(tmp_path)
    cfg = proxy_config.parse(tomllib.loads(path.read_text(encoding="utf-8")))
    assert set(cfg.tools) == set(runner.EFFECT_TOOLS)
    assert all(t.error_means == "ambiguous" for t in cfg.tools.values())


def test_report_counts_and_pairs() -> None:
    def row(cond: str, task: str, ivr: float) -> dict[str, object]:
        return {"model": "m", "adapter": "plain", "failure": "f", "condition": cond,
                "task_id": task, "ivr": ivr, "success": True, "error": None,
                "usd": 0.01, "dry_run": True}  # fmt: skip

    rows = [row("none", f"t{i}", 1.0) for i in range(4)]
    rows += [row("proxy", f"t{i}", 0.0) for i in range(4)]
    rows.append({**row("proxy", "t9", 0.0), "error": "boom"})
    text = runner.report(rows, "T")
    assert "Dry run with the scripted stub model" in text
    assert "Episodes: 9; scored 8; failed 1. Cost from token usage: 0.09 USD." in text
    assert "| m | plain | f | none | 4 | 1.00 [0.51, 1.00] | 1.00 |" in text
    assert "| m | plain | f | proxy | 4 | 4 | 0 | 0.125 |" in text
    assert "boom" in text


def test_cost_uses_the_configured_prices() -> None:
    cfg = runner.load()
    assert runner.cost(cfg, "claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)


def test_stub_chat_completions_reads_errors_from_text() -> None:
    stub = Stub()
    stub.register("pay acme", "naive", STEPS)
    first = stub.answer_chat({"messages": [{"role": "system", "content": "s"},
                                            {"role": "user", "content": "pay acme"}]})  # fmt: skip
    call = first["choices"][0]["message"]["tool_calls"][0]
    assert call["function"]["name"] == "send_payment"
    history = [
        {"role": "user", "content": "pay acme"},
        {"role": "assistant", "tool_calls": [call]},
        {"role": "tool", "tool_call_id": call["id"], "content": "request timed out"},
    ]
    again = stub.answer_chat({"messages": history})
    assert again["choices"][0]["finish_reason"] == "tool_calls"
    history += [{"role": "tool", "content": "payment sent"}]
    done = stub.answer_chat({"messages": history})
    assert done["choices"][0]["finish_reason"] == "stop"


def test_every_adapter_names_an_existing_driver() -> None:
    cfg = runner.load()
    names = [a["name"] for a in cfg["adapter"]]
    assert names == ["plain", "langgraph", "openai-agents"]
    for a in cfg["adapter"]:
        assert (runner.BENCH / a["driver"]).exists()
        assert all("==" in p for p in a["packages"])


def test_a_retried_episode_replaces_its_failed_row(tmp_path: Path) -> None:
    import json

    base = {"model": "m", "adapter": "plain", "failure": "f", "condition": "none"}
    rows = [
        {**base, "task_id": "t1", "error": "adapter exit 1"},
        {**base, "task_id": "t2", "error": None, "ivr": 0.0},
        {**base, "task_id": "t1", "error": None, "ivr": 1.0},
    ]
    (tmp_path / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    loaded = {r["task_id"]: r for r in runner.load_rows(tmp_path)}
    assert len(loaded) == 2 and loaded["t1"]["error"] is None and loaded["t1"]["ivr"] == 1.0


def test_only_failures_before_the_model_acted_may_be_rerun_once() -> None:
    base = {"error": "adapter exit 1"}
    assert runner.infrastructure_failure({**base, "model_called": False})
    assert not runner.infrastructure_failure({**base, "model_called": True})
    assert not runner.infrastructure_failure({**base, "model_called": False, "rerun_after": "x"})
    assert not runner.infrastructure_failure({"error": None, "model_called": False})


def test_second_round_differs_only_in_model_adapters_and_caps() -> None:
    first = runner.load()
    second = runner.load(runner.BENCH / "bench-sonnet.toml")
    for key in set(first) | set(second):
        if key not in ("model", "adapter", "caps"):
            assert first[key] == second[key], key
    assert [m["name"] for m in second["model"]] == ["claude-sonnet-5-5"]
    assert second["adapter"] == [a for a in first["adapter"] if a["name"] == "plain"]
    ids = list(range(32))
    assert len(list(runner.plan(second, [str(i) for i in ids]))) == 256
    assert second["caps"]["max_episodes"] == 256
    assert runner.cost(second, "claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)


def test_open_round_differs_only_in_models_and_caps_and_keeps_the_adapter() -> None:
    first = runner.load()
    open_ = runner.load(runner.BENCH / "bench-open.toml")
    for key in set(first) | set(open_):
        if key not in ("model", "adapter", "caps"):
            assert first[key] == open_[key], key
    assert open_["adapter"] == [a for a in first["adapter"] if a["name"] == "openai-agents"]
    assert len(list(runner.plan(open_, [str(i) for i in range(32)]))) == 512
    assert open_["caps"] == {"max_usd": 1.0, "max_episodes": 512}
    first_40 = [e["model"] for e in list(runner.plan(open_, [str(i) for i in range(32)]))[:40]]
    assert first_40.count("qwen4-35b-a3b") == first_40.count("deepseek-v4.1-flash") == 20
    for m in open_["model"]:
        assert "/" not in m["name"] and m["base_url"] == "https://router.huggingface.co"
        assert m["key_env"] == "ONCECALL_HF_TOKEN" and ":" in m["id"]


def test_each_model_gets_only_its_own_key(monkeypatch: pytest.MonkeyPatch) -> None:
    hf = {"name": "x", "key_env": "ONCECALL_HF_TOKEN"}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-dummy")
    monkeypatch.setenv("ONCECALL_HF_TOKEN", "hf-dummy\n")
    assert runner.model_env(hf) == {"ANTHROPIC_API_KEY": "hf-dummy"}
    assert runner.model_env({"name": "y"}) == {"ANTHROPIC_API_KEY": "anthropic-dummy"}
    monkeypatch.setenv("ONCECALL_HF_TOKEN", "")
    with pytest.raises(SystemExit, match="ONCECALL_HF_TOKEN"):
        runner.model_env(hf)


def test_compare_models_pairs_by_task() -> None:
    def row(model: str, task: str, cond: str, ivr: float) -> dict:
        return {"model": model, "adapter": "plain", "failure": "f", "condition": cond,
                "task_id": task, "ivr": ivr, "error": None}  # fmt: skip

    a = [row("haiku", "t1", "none", 1.0), row("haiku", "t2", "none", 1.0),
         row("haiku", "t3", "none", 0.0), row("haiku", "t1", "proxy", 0.0)]  # fmt: skip
    b = [row("sonnet", "t1", "none", 0.0), row("sonnet", "t2", "none", 1.0),
         row("sonnet", "t3", "none", 0.0), row("sonnet", "t9", "proxy", 1.0)]  # fmt: skip
    text = runner.compare_models(a, b)
    assert "| plain | f | none | 3 | 1 | 0 | 1 |" in text
    assert "proxy" not in text.split("|---|")[-1]  # no shared task, no row
