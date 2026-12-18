"""T130: the results as a dataset, with counts equal to the site's."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from oncecall import dataset, site
from oncecall.cli import main

TODAY = dt.date(2026, 12, 17)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("ds") / "oncecall"
    assert dataset.build(out, TODAY) == []
    return out


def _rows(out: Path, name: str) -> list[dict[str, object]]:
    lines = (out / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_counts_equal_the_site(built: Path) -> None:
    data = site.build()
    rep = data["replication"]
    episodes = _rows(built, "replication_episodes")
    assert len(episodes) == rep["episodes"]
    assert sum(1 for r in episodes if r["error"] is None) == rep["scored"]
    scored = [r for r in episodes if r["error"] is None]
    assert sum(1 for r in scored if r["ivr"] > 0) == rep["repeated"]
    assert len(_rows(built, "frameworks")) == data["frameworks"]["cases"]
    assert _rows(built, "libraries") == data["libraries"]["rows"]
    audit = _rows(built, "audit")
    repeated = [r for r in audit if r["class"] == "repeats, no claim"]
    assert len(repeated) == len(data["audit"]["repeated"])


def test_every_call_belongs_to_a_stored_episode(built: Path) -> None:
    calls = _rows(built, "replication_calls")
    assert calls
    names = {r["episode"] for r in _rows(built, "replication_episodes")}
    assert {c["episode"] for c in calls} <= names
    assert all(len(str(c["result"])) <= 300 for c in calls)


def test_card_lists_each_config_with_its_file_and_count(built: Path) -> None:
    card = (built / "README.md").read_text(encoding="utf-8")
    assert card.startswith("---\nlicense: cc-by-4.0\n")
    for name in dataset.CONFIGS:
        assert f"- config_name: {name}\n  data_files: {name}.jsonl" in card
        assert f"### `{name}` ({len(_rows(built, name))} rows)" in card
    assert "Research project" in card and "IdempotencyBench (MIT licence)" in card
    assert "2026-12-17" in card


def test_a_blocked_name_stops_the_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    real = dataset.rows

    def planted(name_libraries: bool = False) -> dict[str, list[dict[str, object]]]:
        out = real(name_libraries)
        out["frameworks"] = [*out["frameworks"], {"framework": "zeta-guard"}]
        return out

    pc = dataset._publish_check()
    monkeypatch.setattr(dataset, "rows", planted)
    monkeypatch.setattr(pc, "blocked_names", lambda projects, today: {"zeta-guard": "test"})
    monkeypatch.setattr(dataset, "_publish_check", lambda: pc)
    out = tmp_path / "ds"
    problems = dataset.build(out, TODAY)
    assert problems and "frameworks.jsonl" in problems[0]
    assert not out.exists(), "nothing is written when a name is found"


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["dataset", "build", "--out", str(tmp_path / "d"), "--today", "2026-12-17"]) == 0
    assert "written" in capsys.readouterr().out
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == sorted(
        ["README.md", *(f"{n}.jsonl" for n in dataset.CONFIGS)]
    )


def test_dataset_check_agrees_with_a_local_build(built: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "dataset_check", site.ROOT / "scripts" / "dataset_check.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.compare(folder=built) == []
    rows = (built / "frameworks.jsonl").read_text().splitlines()
    (built / "frameworks.jsonl").write_text("\n".join(rows[:-1]) + "\n")
    assert mod.compare(folder=built) == [
        f"framework cases: dataset {len(rows) - 1}, repository {len(rows)}"
    ]
    (built / "frameworks.jsonl").write_text("\n".join(rows) + "\n")
