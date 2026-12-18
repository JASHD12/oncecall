"""T173: `oncecall reproduce` compares a fresh run with the published row."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from oncecall import audit, reproduce
from oncecall.cli import main


def test_list_names_every_target_and_its_needs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["reproduce", "--list"]) == 0
    out = capsys.readouterr().out
    for t in audit.load_targets():
        assert t.name in out and t.server["package"] in out
    assert "Node.js (npx)" in out and "uv (uvx)" in out and "mongodb" in out


def _fake_run(row: dict[str, Any]) -> Any:
    def run_target(target: audit.Target, tool: Any = None, timeout: float = 0) -> dict[str, Any]:
        assert target.server["home"]  # always a temporary home
        return row

    return run_target


def test_equal_and_different_rows(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    published = reproduce.published("sqlite")
    assert published is not None
    monkeypatch.setattr(reproduce, "needs", lambda t: [])
    monkeypatch.setattr(audit, "run_target", _fake_run(copy.deepcopy(published)))
    assert main(["reproduce", "sqlite"]) == 0
    assert "equal to the published row" in capsys.readouterr().out
    changed = copy.deepcopy(published)
    changed["tools"][0]["keyless_retry"] = "safe"
    monkeypatch.setattr(audit, "run_target", _fake_run(changed))
    assert main(["reproduce", "sqlite"]) == 1
    assert "DIFFERS" in capsys.readouterr().out


def test_old_not_checked_equals_the_new_split() -> None:
    row = {"tool": "t", "hints": {}, "hint_false": False, "notes": []}
    old = {"tools": [{**row, "keyless_retry": "not_checked"}]}
    new = {"tools": [{**row, "keyless_retry": "no_probe"}]}
    assert reproduce.compare(new, old)[1]


def test_missing_programs_or_services_exit_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["reproduce", "nope"]) == 2
    assert "no target named" in capsys.readouterr().out
    if not any(n.present for n in reproduce.needs(audit.load_targets("mongodb")[0])[1:2]):
        assert main(["reproduce", "mongodb"]) == 2
        assert "needs" in capsys.readouterr().out
