"""The field guide (T175): every pattern has its servers, configs and facts in place."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "examples" / "guide"
spec = importlib.util.spec_from_file_location("guide_examples", ROOT / "scripts/guide_examples.py")
assert spec and spec.loader
ge = importlib.util.module_from_spec(spec)
sys.modules["guide_examples"] = ge
spec.loader.exec_module(ge)


def test_seven_patterns_each_with_two_small_servers_and_a_config() -> None:
    raw = tomllib.loads((GUIDE / "guide.toml").read_text(encoding="utf-8"))["example"]
    assert len(raw) == 7
    found = ge.examples()
    assert len(found) == 14
    for ex in found:
        server, config = Path(str(ex["server"])), Path(str(ex["config"]))
        assert server.exists() and config.exists(), ex
        assert len(server.read_text(encoding="utf-8").splitlines()) <= ge.MAX_LINES, server
        assert ex["expect"] in {"pass", "fail", "inconclusive"}
    assert {ex["expect"] for ex in found if ex["variant"] == "fixed"} == {"pass"}


def test_the_guide_names_every_pattern_and_links_every_server() -> None:
    text = (ROOT / "docs" / "guide" / "README.md").read_text(encoding="utf-8")
    raw = tomllib.loads((GUIDE / "guide.toml").read_text(encoding="utf-8"))["example"]
    for ex in raw:
        assert (
            ex["title"]
            .replace("idempotentHint", "`idempotentHint`")
            .replace("readOnlyHint", "`readOnlyHint`")
            in text
        ), ex["title"]
        assert f"examples/guide/{ex['pattern']}/failing.py" in text
        assert f"examples/guide/{ex['pattern']}/fixed.py" in text
    assert "2026-07-28" in text and "H22" in text


def test_one_pair_gives_its_declared_results() -> None:
    """The full run is `make guide-examples` (CI job guide-examples); one pair here."""
    for ex in ge.examples()[:2]:
        assert ge.run(ex) == ex["expect"], ex
