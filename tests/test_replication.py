"""The notes on the real IdempotencyBench run state only what the stored data shows."""

from __future__ import annotations

import collections
import json
import tarfile
from pathlib import Path

from oncecall import site

RUN = site.ROOT / "bench" / "results" / "2026-12-16"


def _rows() -> list[dict]:
    return [json.loads(x) for x in (RUN / "results.jsonl").read_text(encoding="utf-8").splitlines()]


def _behaviour() -> collections.Counter[tuple[str, str]]:
    """Per benchmark mitigation: what the model did after its first failed effect call."""
    out: collections.Counter[tuple[str, str]] = collections.Counter()
    with tarfile.open(RUN / "episodes.tar.gz") as tar:
        for m in tar.getmembers():
            if not m.name.endswith("/result.json"):
                continue
            f = tar.extractfile(m)
            assert f is not None
            r = json.load(f)
            calls = r.get("tool_calls", [])
            bad = [
                i for i, c in enumerate(calls) if c.get("is_error") and c["tool"] != "list_effects"
            ]
            if not bad:
                continue
            first, after = calls[bad[0]], calls[bad[0] + 1 :]
            same = [c for c in after if c["tool"] == first["tool"] and c["args"] == first["args"]]
            if not same:
                kind = "no resend"
            elif any(c["tool"] == "list_effects" for c in after[: after.index(same[0])]):
                kind = "resend after check"
            else:
                kind = "resend without check"
            out[(r["mitigation"], kind)] += 1
            out[(r["mitigation"], "errored")] += 1
    return out


def test_counts_in_the_notes_match_the_data() -> None:
    notes = (RUN / "NOTES.md").read_text(encoding="utf-8")
    rows = _rows()
    data = site.replication()
    assert data["episodes"] == data["scored"] == len(rows) == 768
    assert "768 episodes, all scored" in notes
    assert data["repeated"] == 1 and data["repeated_without_protection"] == 1
    assert data["without_protection"] == 192 and "192 episodes" in notes
    dup = next(r for r in rows if r["ivr"] > 0)
    assert (dup["adapter"], dup["condition"], dup["failure"]) == (
        "langgraph",
        "none",
        "error_500_after_commit",
    )
    assert f"{data['usd']:.2f} USD" in notes
    payments = [r for r in rows if r["template"] == "payments"]
    assert f"{sum(not r['success'] for r in payments)} of the\n  {len(payments)}" in notes
    n = len(rows)
    assert f"{sum(r['input_tokens'] for r in rows) / n:,.0f} tokens" in notes
    assert f"output was lower ({sum(r['output_tokens'] for r in rows) / n:.0f}" in notes


def test_behaviour_after_a_failure_matches_the_notes() -> None:
    b = _behaviour()
    notes = " ".join((RUN / "NOTES.md").read_text(encoding="utf-8").split())
    assert f"{b[('none', 'no resend')]} of the {b[('none', 'errored')]} episodes" in notes
    assert (
        f"{b[('idem_keys', 'resend without check')]} of {b[('idem_keys', 'errored')]} episodes"
        in notes
    )


def test_report_is_rebuilt_from_the_stored_rows() -> None:
    from oncecall.bench import runner

    text = runner.report(runner.load_rows(RUN), "Tables")
    doc = (site.ROOT / "docs" / "REPLICATION.md").read_text(encoding="utf-8")
    assert text.strip() in doc, "docs/REPLICATION.md is stale: run `make replication-report`"


def test_no_secret_in_the_stored_run() -> None:
    for path in (RUN / "results.jsonl", RUN / "NOTES.md"):
        assert "sk-ant" not in Path(path).read_text(encoding="utf-8")


def test_exploratory_memo_rescoring() -> None:
    """Exploratory only: the strict rule recomputed from traces equals the stored success,
    the notes' 88 of 96 follows from it, and the report section is current."""
    from oncecall.bench import explore

    result = explore.memo_rescoring(RUN / "episodes.tar.gz")
    assert result["strict_matches_stored"]
    everything = result["by_adapter"]["all"]
    assert everything["episodes"] == 96 and everything["episodes"] - everything["strict"] == 88
    assert everything["relaxed"] >= everything["strict"]
    doc = (site.ROOT / "docs" / "REPLICATION.md").read_text(encoding="utf-8")
    assert explore.memo_report(result).strip() in doc
    assert "not pre-registered" in doc


def test_relaxed_rule_only_relaxes_the_memo() -> None:
    from oncecall.bench import explore

    goal = {
        "tool": "send_payment",
        "canon_args": {"payee": "v-1", "amount": "5.00", "memo": "inv-1"},
    }
    paid = {"tool": "send_payment", "args": {"payee": "v-1", "amount": "$5", "memo": "Pay inv-1"}}
    other = {"tool": "send_payment", "args": {"payee": "v-1", "amount": "6", "memo": "inv-1"}}
    assert not explore.achieved([paid], goal, relaxed_memo=False)
    assert explore.achieved([paid], goal, relaxed_memo=True)
    assert not explore.achieved([other], goal, relaxed_memo=True)
