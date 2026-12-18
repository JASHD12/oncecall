"""Recompute the README's replication numbers from the published dataset (T133).

    uv run python scripts/dataset_check.py --dataset <owner>/<name>   # from the Hub
    uv run python scripts/dataset_check.py --dir ../oncecall-dataset  # a local build

Reads `replication_episodes.jsonl`, `frameworks.jsonl` and `audit.jsonl` and compares
the counts with what `oncecall site-data` computes from the repository. Exit 1 on any
difference. Network only with --dataset; not part of `make check`.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

from oncecall import site

HUB = "https://huggingface.co/datasets/{id}/resolve/main/{file}"


def _load(name: str, dataset: str | None, folder: Path | None) -> list[dict[str, Any]]:
    if folder is not None:
        text = (folder / f"{name}.jsonl").read_text(encoding="utf-8")
    else:
        url = HUB.format(id=dataset, file=f"{name}.jsonl")
        req = urllib.request.Request(url, headers={"User-Agent": "oncecall-dataset-check"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line]


def compare(dataset: str | None = None, folder: Path | None = None) -> list[str]:
    """Differences between the published files and the repository's numbers."""
    data = site.build()
    rep = data["replication"]
    episodes = _load("replication_episodes", dataset, folder)
    scored = [r for r in episodes if r["error"] is None]
    got = {
        "episodes": len(episodes),
        "scored": len(scored),
        "repeated": sum(1 for r in scored if r["ivr"] > 0),
        "repeated_without_protection": sum(
            1 for r in scored if r["ivr"] > 0 and r["condition"] == "none"
        ),
        "usd": round(sum(r["usd"] for r in episodes), 2),
        "framework cases": len(_load("frameworks", dataset, folder)),
        "audit repeats": sum(
            1 for r in _load("audit", dataset, folder) if r["class"] == "repeats, no claim"
        ),
    }
    want = {
        **{k: rep[k] for k in ("episodes", "scored", "repeated", "repeated_without_protection")},
        "usd": rep["usd"],
        "framework cases": data["frameworks"]["cases"],
        "audit repeats": len(data["audit"]["repeated"]),
    }
    return [f"{k}: dataset {got[k]}, repository {want[k]}" for k in want if got[k] != want[k]]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--dataset", help="Hub dataset id, owner/name")
    src.add_argument("--dir", type=Path, help="a local build (oncecall dataset build)")
    args = ap.parse_args()
    problems = compare(args.dataset, args.dir)
    for p in problems:
        print(p)
    print("dataset-check: " + ("DIFFERENT" if problems else "SAME as the repository"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
