"""M16: the rephrase pair set rebuilds to the committed file; the methods behave."""

from __future__ import annotations

from pathlib import Path

from oncecall import site
from oncecall.bench import rephrase
from oncecall.cli import main


def test_pairs_rebuild_to_the_committed_file(tmp_path: Path) -> None:
    out = tmp_path / "pairs.jsonl"
    assert main(["rephrase", "pairs", "--out", str(out)]) == 0
    assert out.read_bytes() == (site.ROOT / rephrase.PAIRS).read_bytes()


def test_splits_keep_task_types_whole() -> None:
    pairs, skipped = rephrase.build_pairs(site.ROOT / rephrase.ARCHIVE)
    by: dict[str, set[str]] = {}
    for p in pairs:
        by.setdefault(p["template"], set()).add(p["split"])
    assert all(len(s) == 1 for s in by.values())
    assert {p["label"] for p in pairs} == {"same", "different"}
    assert skipped == {"no single goal": 0}


def test_methods_on_hand_made_arguments() -> None:
    a = {"payee": "vendor-1", "amount": "10.00", "memo": "Payment for invoice-9"}
    assert rephrase.exact(a, dict(a))
    assert rephrase.normalised(a, {**a, "amount": "10", "memo": "payment for INVOICE-9 "})
    assert not rephrase.normalised(a, {**a, "memo": "invoice-9 payment"})
    assert rephrase.fields_and_overlap(a, {**a, "memo": "invoice-9 payment for"})
    assert not rephrase.fields_and_overlap(a, {**a, "payee": "vendor-2"})
    assert not rephrase.fields_and_overlap(a, {**a, "memo": "refund"})


def test_committed_result_rebuilds_and_nothing_meets_the_rule() -> None:
    import json

    lines = (site.ROOT / rephrase.PAIRS).read_text(encoding="utf-8").splitlines()
    pairs = [json.loads(line) for line in lines]
    result = rephrase.evaluate(pairs)
    stored = json.loads((site.ROOT / "audit" / "results" / "rephrase.json").read_text())
    assert stored == json.loads(json.dumps(result))
    exact = result["methods"]["exact arguments"]["test"]["caught"]
    assert not any(
        rephrase.meets_rule(r["test"], exact, 0.0) for r in result["methods"].values()
    ), "docs/REPHRASE.md reports that no method met the rule"
    doc = (site.ROOT / "docs" / "REPHRASE.md").read_text(encoding="utf-8")
    assert rephrase.report(result) in doc
