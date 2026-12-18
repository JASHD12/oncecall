"""Rephrased repeats (M16): pairs of effect calls from the stored round-1 traces, and
methods that decide whether two calls are the same intended effect.

Plan: docs/REPHRASE.md (written before any method was run). Exploratory, not part of
the pre-registered replication.

Labels come from the benchmark's own goals, never from a method:

- **same**: two calls to the same tool in one episode that both reach the same goal
  (the benchmark's matching, with the memo rule relaxed as in
  :func:`oncecall.bench.explore.achieved`). A retry of one effect.
- **different**: the first call to a tool in one task and the first call to the same
  tool in the next task (task ids in order) of the same template, under the same
  model, adapter, failure and condition. Different goals, so different effects.

Pairs whose calls reach no goal, or more than one, are left out and counted.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from oncecall.bench.explore import _matches, episodes, normalize_value
from oncecall.bench.runner import EFFECT_TOOLS

ARCHIVE = "bench/results/2026-12-16/episodes.tar.gz"
PAIRS = "audit/results/rephrase-pairs.jsonl"
#: Free-text arguments, the ones a model could reword (from the stored calls).
FREE_TEXT = {"memo", "title", "subject"}


def _goal(call: dict[str, Any], goals: list[dict[str, Any]]) -> int | None:
    hits = [
        i
        for i, g in enumerate(goals)
        if g["tool"] == call["tool"]
        and all(
            _matches(k, (call.get("args") or {}).get(k), w, True)
            for k, w in g["canon_args"].items()
        )
    ]
    return hits[0] if len(hits) == 1 else None


def split_of(template: str) -> str:
    """Whole task types go to one split: "test" for about half, by a fixed hash."""
    return "test" if hashlib.sha256(template.encode()).digest()[0] % 2 else "dev"


def build_pairs(archive: Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The labelled pairs and the counts of what was left out."""
    out: list[dict[str, Any]] = []
    skipped = {"no single goal": 0}
    firsts: dict[tuple[str, ...], list[tuple[str, str, int, dict[str, Any]]]] = defaultdict(list)
    for name, r in episodes(archive):
        model, adapter, failure, condition, task = name.split("__")
        template = task.rsplit("-", 1)[0]
        calls = [
            (i, c) for i, c in enumerate(r.get("tool_calls") or []) if c["tool"] in EFFECT_TOOLS
        ]
        seen_tools: set[str] = set()
        for i, c in calls:
            if c["tool"] not in seen_tools:
                seen_tools.add(c["tool"])
                firsts[(template, c["tool"], model, adapter, failure, condition)].append(
                    (task, name, i, c)
                )
        for (ia, a), (ib, b) in itertools.combinations(calls, 2):
            if a["tool"] != b["tool"]:
                continue
            ga, gb = _goal(a, r["goals"]), _goal(b, r["goals"])
            if ga is None or gb is None:
                skipped["no single goal"] += 1
                continue
            out.append(_pair(template, a["tool"], (name, ia, a), (name, ib, b),
                             "same" if ga == gb else "different", "same episode"))  # fmt: skip
    for key, items in sorted(firsts.items()):
        items.sort(key=lambda x: x[0])
        for (_, na, ia, a), (_, nb, ib, b) in itertools.pairwise(items):
            out.append(_pair(key[0], key[1], (na, ia, a), (nb, ib, b), "different", "next task"))
    out.sort(key=lambda p: p["pair_id"])
    return out, skipped


Side = tuple[str, int, dict[str, Any]]


def _pair(template: str, tool: str, a: Side, b: Side, label: str, source: str) -> dict[str, Any]:
    pid = hashlib.sha256(f"{a[0]}#{a[1]}|{b[0]}#{b[1]}".encode()).hexdigest()[:16]
    return {
        "pair_id": pid,
        "template": template,
        "split": split_of(template),
        "tool": tool,
        "a": {"episode": a[0], "index": a[1], "args": a[2].get("args") or {}},
        "b": {"episode": b[0], "index": b[1], "args": b[2].get("args") or {}},
        "label": label,
        "source": source,
    }


def write_pairs(archive: Path, out: Path) -> dict[str, Any]:
    """Write the pairs as JSON lines; return a summary."""
    pairs, skipped = build_pairs(archive)
    out.write_text("".join(json.dumps(p, sort_keys=True) + "\n" for p in pairs), encoding="utf-8")
    by: dict[str, int] = defaultdict(int)
    for p in pairs:
        by[f"{p['split']} {p['label']}"] += 1
    return {
        "pairs": len(pairs),
        "by_split_and_label": dict(sorted(by.items())),
        "left_out": skipped,
    }


def _norm(args: dict[str, Any]) -> dict[str, str]:
    return {k: normalize_value(v) for k, v in args.items()}


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.casefold()))


def exact(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """The arguments are equal as sent (what a key built from the arguments sees)."""
    return a == b


def normalised(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Equal after the benchmark's normalisation (case, spaces, quotes, number format)."""
    return _norm(a) == _norm(b)


def fields_and_overlap(a: dict[str, Any], b: dict[str, Any], threshold: float = 0.5) -> bool:
    """Structured arguments equal after normalisation; free text sharing at least
    ``threshold`` of its words (Jaccard)."""
    if set(a) != set(b):
        return False
    na, nb = _norm(a), _norm(b)
    for k in a:
        if k in FREE_TEXT:
            wa, wb = _words(na[k]), _words(nb[k])
            if wa | wb and len(wa & wb) / len(wa | wb) < threshold:
                return False
        elif na[k] != nb[k]:
            return False
    return True


METHODS: dict[str, Callable[[dict[str, Any], dict[str, Any]], bool]] = {
    "exact arguments": exact,
    "normalised arguments": normalised,
    "fields + word overlap >= 0.5": fields_and_overlap,
}


def evaluate(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Every method on every split (docs/REPHRASE.md, Metrics). No timings: they vary."""
    from oncecall.bench.stats import wilson

    result: dict[str, Any] = {
        "label": "exploratory, not pre-registered",
        "plan": "docs/REPHRASE.md",
        "pairs": PAIRS,
        "methods": {},
    }
    for name, method in METHODS.items():
        per: dict[str, Any] = {}
        for split in ("dev", "test"):
            rows = [p for p in pairs if p["split"] == split]
            same = [p for p in rows if p["label"] == "same"]
            reworded = [p for p in same if p["a"]["args"] != p["b"]["args"]]
            diff = [p for p in rows if p["label"] == "different"]
            caught = sum(1 for p in same if method(p["a"]["args"], p["b"]["args"]))
            caught_reworded = sum(1 for p in reworded if method(p["a"]["args"], p["b"]["args"]))
            held = sum(1 for p in diff if method(p["a"]["args"], p["b"]["args"]))
            lo, hi = wilson(held, len(diff))
            per[split] = {
                "same": len(same),
                "caught": caught,
                "same_reworded": len(reworded),
                "caught_reworded": caught_reworded,
                "different": len(diff),
                "false_holds": held,
                "false_hold_interval": [round(lo, 4), round(hi, 4)],
                "precision": round(caught / (caught + held), 4) if caught + held else None,
            }
        result["methods"][name] = per
    return result


def meets_rule(test: dict[str, Any], exact_caught: int, median_ms: float) -> bool:
    """The shipping rule of docs/REPHRASE.md, on the test split."""
    extra = test["caught"] - exact_caught
    rate = test["false_holds"] / test["different"] if test["different"] else 0.0
    return (
        extra >= 1 and rate <= 0.01 and test["false_hold_interval"][1] <= 0.05 and median_ms <= 1.0
    )


def timing_ms(pairs: list[dict[str, Any]], method: Callable[..., bool], rounds: int = 5) -> float:
    """Median milliseconds per pair over ``rounds`` passes (printed, not stored)."""
    import statistics
    import time

    times = []
    for _ in range(rounds):
        start = time.perf_counter()
        for p in pairs:
            method(p["a"]["args"], p["b"]["args"])
        times.append((time.perf_counter() - start) * 1000 / max(1, len(pairs)))
    return statistics.median(times)


def report(result: dict[str, Any]) -> str:
    """The result section for docs/REPHRASE.md."""
    lines = ["| method | split | same caught | reworded caught | false holds [95%] | precision |",
             "|---|---|---:|---:|---|---:|"]  # fmt: skip
    for name, per in result["methods"].items():
        for split, r in per.items():
            lo, hi = r["false_hold_interval"]
            lines.append(
                f"| {name} | {split} | {r['caught']} of {r['same']} | "
                f"{r['caught_reworded']} of {r['same_reworded']} | "
                f"{r['false_holds']} of {r['different']} [{lo:.3f}, {hi:.3f}] | {r['precision']} |"
            )
    return "\n".join(lines) + "\n"
