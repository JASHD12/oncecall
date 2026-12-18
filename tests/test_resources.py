"""T170: what an installed package can do, and one sentence for what needs a checkout."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from oncecall import resources
from oncecall.cli import NEEDS_CHECKOUT, main

ROOT = Path(__file__).resolve().parents[1]


def test_in_a_checkout_the_originals_are_read() -> None:
    assert resources.checkout() == ROOT
    assert resources.audit_targets() == ROOT / "audit" / "targets"
    assert resources.published_results() == ROOT / "audit" / "results" / "round3.json"


@pytest.mark.parametrize("argv", [["audit", "--report"], ["site-data"], ["rephrase", "eval"]])
def test_checkout_commands_say_so_from_a_wheel(
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(resources, "_CANDIDATE", tmp_path)  # as in site-packages
    assert resources.checkout() is None
    assert main(argv) == 2
    out = capsys.readouterr().out.strip()
    assert "needs a checkout of the repository" in out and out.count("\n") == 0


def test_the_wheel_carries_what_reproduce_reads() -> None:
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    included = meta["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert included["audit/targets"] == "oncecall/data/targets"
    name = f"audit/results/{resources.PUBLISHED_ROUND}.json"
    assert included[name] == f"oncecall/data/results/{resources.PUBLISHED_ROUND}.json"
    assert (ROOT / "src" / "oncecall" / "py.typed").exists()
    assert {"audit", "site-data", "bench"} <= NEEDS_CHECKOUT
    assert not {"check", "world", "proxy"} & NEEDS_CHECKOUT


def test_mcp_is_a_range_and_the_lock_pins_it() -> None:
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "mcp>=2.1.0,<3" in meta["project"]["dependencies"]
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "mcp"\nversion = "2.3.0"' in lock
