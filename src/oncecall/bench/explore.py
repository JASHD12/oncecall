"""Exploratory analyses of the stored replication. Not pre-registered.

Nothing here changes the pre-registered results (`bench/PREREGISTRATION.md`); every
output says "exploratory". The analyses read only the stored traces
(`bench/results/<date>/episodes.tar.gz`), never the model.

Memo rescoring: the benchmark counts a payment as achieved only if every argument,
the memo included, equals the goal after normalisation. Many episodes wrote the memo
as "Payment for invoice-…" for the goal "invoice-…". Here a payment also counts when
payee and amount match and the memo *contains* the goal memo.
"""

from __future__ import annotations

import json
import re
import tarfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# Copied from IdempotencyBench (MIT licence), src/idempotencybench/world.py at commit
# 8d1c19c614f395e76749bdbb5cbb72f3f5175f28, so the strict rule here is the benchmark's.
_NUMERIC_RE = re.compile(r"^[$€£]?\s*-?[\d,]+(\.\d+)?$")


def normalize_value(v: Any) -> str:
    """The benchmark's normalisation: case, whitespace, quotes, currency, separators."""
    s = re.sub(r"\s+", " ", str(v).strip()).strip("'\"").strip()
    if _NUMERIC_RE.match(s):
        try:
            d = Decimal(s.lstrip("$€£ ").replace(",", ""))
            return format(d.normalize(), "f")
        except InvalidOperation:
            pass
    return s.casefold()


def _matches(key: str, have: Any, want: Any, relaxed_memo: bool) -> bool:
    h, w = normalize_value(have), normalize_value(want)
    return w in h if relaxed_memo and key == "memo" else h == w


def achieved(effects: list[dict[str, Any]], goal: dict[str, Any], relaxed_memo: bool) -> bool:
    """Whether some effect reaches the goal (the benchmark's rule when not relaxed)."""
    for e in effects:
        if e.get("tool") != goal["tool"]:
            continue
        args = e.get("args") or {}
        if all(
            _matches(k, args.get(k), want, relaxed_memo) for k, want in goal["canon_args"].items()
        ):
            return True
    return False


def episodes(archive: Path) -> list[tuple[str, dict[str, Any]]]:
    """(episode directory name, result.json) for every stored episode."""
    out = []
    with tarfile.open(archive) as tar:
        for m in tar.getmembers():
            if m.isfile() and m.name.endswith("/result.json"):
                f = tar.extractfile(m)
                if f is not None:
                    out.append((m.name.split("/")[-2], json.load(f)))
    return sorted(out)


def memo_rescoring(archive: Path) -> dict[str, Any]:
    """Strict (the benchmark's rule, recomputed) and relaxed success on payments."""
    by_adapter: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    mismatches = 0
    for name, r in episodes(archive):
        if not r.get("task_id", "").startswith("payments-"):
            continue
        adapter = name.split("__")[1]
        effects = (r.get("ledger") or {}).get("effects") or []
        goals = r.get("goals") or []
        strict = all(achieved(effects, g, relaxed_memo=False) for g in goals)
        relaxed = all(achieved(effects, g, relaxed_memo=True) for g in goals)
        mismatches += strict != bool(r.get("success"))
        for key in (adapter, "all"):
            row = by_adapter[key]
            row["episodes"] += 1
            row["strict"] += strict
            row["relaxed"] += relaxed
    return {
        "label": "exploratory, not pre-registered",
        "rule": (
            "payee and amount equal after the benchmark's normalisation; "
            "memo contains the goal memo"
        ),
        "strict_matches_stored": mismatches == 0,
        "by_adapter": {k: dict(v) for k, v in sorted(by_adapter.items())},
    }


def memo_report(result: dict[str, Any]) -> str:
    """A Markdown section for docs/REPLICATION.md."""
    lines = [
        "## Exploratory: payments memo rescoring (not pre-registered)",
        "",
        "Not part of the pre-registered analysis; the results above are unchanged. Rule: "
        + result["rule"]
        + ". The strict column recomputes the benchmark's own rule from the stored traces"
        + (
            " and matches the stored success for every episode."
            if result["strict_matches_stored"]
            else "; it does NOT match the stored success for every episode."
        ),
        "",
        "| adapter | payments episodes | achieved (benchmark rule) | achieved (memo contains) |",
        "|---|---:|---:|---:|",
    ]
    for adapter, row in result["by_adapter"].items():
        lines.append(f"| {adapter} | {row['episodes']} | {row['strict']} | {row['relaxed']} |")
    return "\n".join(lines) + "\n"
