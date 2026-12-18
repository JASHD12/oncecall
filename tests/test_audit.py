"""Offline tests for the audit harness (no network, no third-party servers)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from oncecall import audit


def test_every_target_parses_and_pins_a_version() -> None:
    targets = audit.load_targets()
    assert {t.name for t in targets} >= {"filesystem", "git", "memory"}
    for t in targets:
        assert t.server["version"] and t.server["version"] in " ".join(t.server["command"])
        assert t.server["ecosystem"] in {"npm", "pypi"}
        assert t.tools, t.name


def test_launch_passes_only_allowlisted_environment(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("SECRET_TOKEN", "do-not-pass")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:1")
    target = audit.load_targets("memory")[0]
    params = audit._launch(target, tmp_path)
    assert params.env is not None
    assert "SECRET_TOKEN" not in params.env
    assert params.env.get("HTTPS_PROXY") == "http://proxy.invalid:1"
    assert f"MEMORY_FILE_PATH={tmp_path}/memory.jsonl" in params.args[1]


def test_report_is_rebuilt_from_stored_results_and_lists_findings() -> None:
    data = {
        "round": "t",
        "date": "2026-12-15",
        "targets": [
            {
                "target": "x",
                "package": "pkg",
                "version": "1.0",
                "ecosystem": "npm",
                "source": "s",
                "selection": "why",
                "mode": "legacy",
                "error": None,
                "server_stderr_tail": "",
                "tools": [
                    {
                        "tool": "put",
                        "keyless_retry": "repeats",
                        "same_key_retry": "not_checked",
                        "hints": {"idempotentHint": True},
                        "hint_false": True,
                        "notes": [],
                    },
                    {
                        "tool": "add",
                        "keyless_retry": "repeats",
                        "same_key_retry": "not_checked",
                        "hints": {"idempotentHint": False},
                        "hint_false": False,
                        "notes": [],
                    },
                ],
            }
        ],
    }
    md = audit.render_markdown(data)
    assert "uv run oncecall audit --target x --tool put" in md
    assert "`add`" in md and md.count("Reproduce:") == 1


def test_stored_round_matches_the_committed_report() -> None:
    committed = (audit.ROOT / "docs" / "AUDIT.md").read_text(encoding="utf-8")
    name = re.search(r"Round `([^`]+)`", committed)
    assert name is not None
    data = json.loads((audit.RESULTS / f"{name.group(1)}.json").read_text(encoding="utf-8"))
    assert audit.render_markdown(data, audit.stored_contrib()) == committed


def test_target_needing_a_missing_service_is_not_run(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("ONCECALL_AUDIT_MONGODB_URL", raising=False)
    record = audit.run_target(audit.load_targets("mongodb")[0])
    assert record["not_run"] and "ONCECALL_AUDIT_MONGODB_URL" in record["not_run"]
    assert record["tools"] == [] and record["error"] is None


def test_home_is_isolated_but_package_caches_are_shared(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("HOME", "/real/home")
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    monkeypatch.delenv("NPM_CONFIG_CACHE", raising=False)
    target = audit.load_targets("basic-memory")[0]
    params = audit._launch(target, tmp_path, audit._mapping(target, tmp_path, "r1"))
    assert params.env is not None
    assert params.env["HOME"] == str(tmp_path / "home")
    assert params.env["UV_CACHE_DIR"] == "/real/home/.cache/uv"
    assert params.env["NPM_CONFIG_CACHE"] == "/real/home/.npm"


def test_summary_counts_classes() -> None:
    tool = {"keyless_retry": "safe", "hint_false": False, "hints": {}, "notes": [], "tool": "a"}
    data = {
        "round": "t",
        "date": "d",
        "targets": [
            {"error": None, "not_run": None, "tools": [tool, {**tool, "keyless_retry": "repeats"}]},
            {"error": None, "not_run": "needs a local mongodb", "tools": []},
            {"error": "boom", "tools": []},
        ],
    }
    c = audit.summarize(data)
    assert (c["targets"], c["ran"], c["not_run"], c["errors"], c["cases"]) == (3, 1, 1, 1, 2)
    assert (c["safe"], c["repeats, no claim"], c["false hint"]) == (1, 1, 0)


def test_labelled_cases_are_unique_per_target() -> None:
    for t in audit.load_targets():
        names = [c.get("label", c["name"]) for c in t.tools]
        assert len(names) == len(set(names)), t.name


def test_merge_keeps_old_rows_and_marks_them() -> None:
    row = {
        "error": None,
        "not_run": None,
        "tools": [],
        "package": "p",
        "version": "1",
        "ecosystem": "pypi",
        "selection": "s",
        "source": "u",
    }
    base = {
        "round": "r2",
        "date": "d1",
        "targets": [{**row, "target": "a"}, {**row, "target": "b"}],
    }
    new = {"round": "r3", "date": "d2", "targets": [{**row, "target": "b", "version": "2"}]}
    merged = audit.merge_rounds(base, new)
    assert [r["target"] for r in merged["targets"]] == ["a", "b"]
    assert merged["targets"][0]["carried_from"] == "r2"
    assert "carried_from" not in merged["targets"][1] and merged["targets"][1]["version"] == "2"
    assert "Taken over unchanged from `r2` (not run again): `a`." in audit.render_markdown(merged)
    again = audit.merge_rounds(merged, {"round": "r4", "date": "d3", "targets": []})
    assert {r["carried_from"] for r in again["targets"]} == {"r2", "r3"}


def test_redis_target_is_not_run_without_its_service(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("ONCECALL_AUDIT_REDIS_URL", raising=False)
    record = audit.run_target(audit.load_targets("redis")[0])
    assert record["not_run"] and "ONCECALL_AUDIT_REDIS_URL" in record["not_run"]


def _contrib(hint_false: bool, package: str = "some-server") -> dict:
    tool = {"tool": "put", "keyless_retry": "repeats", "hint_false": hint_false,
            "hints": {"idempotentHint": hint_false}, "notes": []}  # fmt: skip
    target = {"target": "t", "package": package, "version": "1.0", "ecosystem": "pypi",
              "source": "s", "selection": "why", "error": None, "not_run": None,
              "tools": [tool]}  # fmt: skip
    return {"round": "contrib", "date": "2027-01-20", "targets": [target]}


def test_contributed_false_hints_wait_for_the_maintainer(tmp_path) -> None:
    disclosure = tmp_path / "d.toml"
    disclosure.write_text(
        '[[project]]\nname = "told"\nstatus = "reported"\nsent = "2027-01-06"\nnames = []\n'
        '[[project]]\nname = "early"\nstatus = "reported"\nsent = "2027-01-15"\nnames = []\n'
    )
    shown = "\n".join(audit.render_contrib(_contrib(False), disclosure))
    assert "`some-server`" in shown and "repeats, no claim" in shown
    hidden = "\n".join(audit.render_contrib(_contrib(True), disclosure))
    assert "some-server" not in hidden and "Withheld: 1" in hidden
    assert audit.may_name("told-mcp", "2027-01-20", disclosure)  # 14 days after sending
    assert not audit.may_name("early-mcp", "2027-01-20", disclosure)
    assert not audit.may_name("unknown", "2030-01-01", disclosure)  # never told
    told = "\n".join(audit.render_contrib(_contrib(True, "told-mcp"), disclosure))
    assert "`told-mcp`" in told and "false hint" in told


def test_the_sample_contributed_target_loads() -> None:
    (sample,) = audit.load_targets("sample-practice-orders", audit.CONTRIB)
    assert sample.server["contributed_by"] and sample.tools[0]["probe"]
    assert not {t.name for t in audit.load_targets()} & {sample.name}


def test_the_sample_contributed_target_runs_end_to_end() -> None:
    data = audit.run_round("contrib", "2026-12-17", ["sample-practice-orders"], None, None,
                           audit.CONTRIB)  # fmt: skip
    (target,) = data["targets"]
    assert target["error"] is None and target["contributed_by"]
    (row,) = target["tools"]
    assert row["keyless_retry"] == "repeats"  # lookup_only: a lost response repeats redeem
    page = "\n".join(audit.render_contrib(data))
    assert "`oncecall-practice-orders`" in page and "| `redeem` | repeats |" in page
