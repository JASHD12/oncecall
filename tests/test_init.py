"""T172: `oncecall init` drafts a config from the tool list and never calls a tool."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client

from oncecall import init
from oncecall.check.mcp_check import ConfigError, check_tools, load_config, outcome
from oncecall.cli import main
from oncecall.world.mcp_server import make_world_server
from oncecall.world.services import GroundTruth, ServiceMode


def tool(name: str, props: dict[str, Any], required: list[str], ro: bool | None = False):  # type: ignore[no-untyped-def]
    return init.ToolInfo(name, ro, {"type": "object", "properties": props, "required": required})


S = {"type": "string"}


def test_world_drafts_run_unchanged_and_no_tool_is_called(tmp_path: Path) -> None:
    truth = GroundTruth()
    server, _ = make_world_server("orders", ServiceMode.KEYS, truth)
    tools = anyio.run(init.list_tools, lambda: Client(server))
    assert truth.effects == []  # listing called nothing
    path = tmp_path / "oncecall.toml"
    path.write_text(init.render(init.plan(tools), "memory"))
    cases = load_config(path)
    assert [c.name for c in cases] == ["redeem", "switch", "instalment"]
    assert all(c.key_argument == "idempotency_key" for c in cases)
    reports = anyio.run(check_tools, lambda: Client(server), cases)
    assert outcome(reports).value == "pass"


def test_name_pairing_and_arguments() -> None:
    tools = [
        tool(
            "create_order",
            {"order_id": S, "amount": {"type": "integer", "minimum": 5}, "idempotencyKey": S},
            ["order_id", "amount"],
        ),
        tool("get_order", {"order_id": S}, ["order_id"], ro=True),
        tool("list_orders", {}, [], ro=True),
        tool("write_file", {"path": S, "content": S}, ["path", "content"]),
        tool("read_file", {"path": S}, ["path"], ro=True),
        tool("delete_order", {"order_id": S}, ["order_id"]),
        tool("getStatus", {}, [], ro=None),  # not marked, reads by its name
        tool("reset", {}, []),  # nothing to tag, no read tool on the same thing
    ]
    drafts = {d.name: d for d in init.plan(tools)}
    assert set(drafts) == {"create_order", "write_file", "delete_order", "getStatus", "reset"}
    create = drafts["create_order"]
    assert create.arguments == {"order_id": "oncecall-{tag}", "amount": 5}
    assert create.key_argument == "idempotencyKey"
    assert create.probe == {"tool": "get_order", "arguments": {"order_id": "oncecall-{tag}"}}
    assert drafts["write_file"].probe == {"tool": "read_file",
                                          "arguments": {"path": "oncecall-{tag}"}}  # fmt: skip
    assert drafts["write_file"].arguments == {"path": "oncecall-{tag}", "content": "oncecall-test"}
    assert drafts["delete_order"].todos() == ["delete_order: setup_calls[0].tool"]
    assert drafts["getStatus"].disabled
    assert {t.split(": ")[1] for t in drafts["reset"].todos()} == {
        "arguments.oncecall_note", "probe.tool"}  # fmt: skip


def test_render_is_valid_toml_with_the_warning() -> None:
    tools = [tool("send", {"to": {"type": "string", "format": "email"}, "ref": S}, ["to", "ref"]),
             tool("peek", {}, [], ro=None)]  # fmt: skip
    text = init.render(init.plan(tools), "x")
    assert "USE A TEST INSTANCE" in text and "No tool was called" in text
    data = tomllib.loads(text)
    assert [t["name"] for t in data["tool"]] == ["send"]  # peek is commented out
    assert data["tool"][0]["arguments"] == {
        "to": "oncecall-test@example.org",
        "ref": "oncecall-{tag}",
    }
    assert '# name = "peek"' in text


def test_check_refuses_a_config_with_todo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "oncecall.toml"
    path.write_text(init.render(init.plan([tool("reset", {}, [])]), "x"))
    with pytest.raises(ConfigError, match="TODO"):
        load_config(path)
    code = main(["check", "--stdio", "true", "--config", str(path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 2 and data["result"] == "error"
    assert (
        "reset: probe.tool" in data["error"] and "reset: arguments.oncecall_note" in data["error"]
    )


def test_init_over_stdio_refuses_to_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "oncecall.toml"
    cmd = f"{sys.executable} -m oncecall.cli world --service notify --mode keys"
    assert main(["init", "--stdio", cmd, "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "1 to check" in printed and "0 TODO" in printed and "test instance" in printed
    assert sys.executable not in out.read_text()  # the header names only the program
    assert main(["init", "--stdio", cmd, "--out", str(out)]) == 2


def test_the_table_in_docs_init_is_computed_from_the_recorded_lists() -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("init_eval", root / "scripts/init_eval.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["init_eval"] = mod
    spec.loader.exec_module(mod)
    block, rows = mod.compute()
    doc = (root / "docs" / "INIT.md").read_text(encoding="utf-8")
    assert mod.START + "\n" + block + "\n" + mod.END in doc
    assert len(rows) == len(list((root / "audit" / "targets").glob("*.toml")))
