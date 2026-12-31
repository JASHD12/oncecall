"""``python -m expert run --agent rules --split dev`` and ``python -m expert report FILE...``."""

from __future__ import annotations

import argparse
import json
import random
import time
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

from expert.env import Case, Episode, cases, misplaced, parse
from expert.rules import AGENTS, Agent, informed
from expert.surfaces import OFFERS

VERDICTS = ("right", "held", "lucky", "repeated", "false_done", "unfinished")


def endpoint(url: str, model: str, max_tokens: int, suffix: str = "") -> Agent:
    """An agent behind an OpenAI-compatible chat endpoint, greedy decoding, no retries.

    A conversation seen before gets the same answer without a new request: episodes that
    differ only in their hidden fault start with identical messages.
    """
    known: dict[str, str] = {}

    def agent(messages: list[dict[str, str]]) -> str:
        system = {**messages[0], "content": messages[0]["content"] + suffix}
        sent = [system, *messages[1:]]
        if (seen := json.dumps(sent)) in known:
            return known[seen]
        body = {"model": model, "messages": sent, "temperature": 0, "max_tokens": max_tokens}
        request = urllib.request.Request(
            url.rstrip("/") + "/v1/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=900) as reply:
            known[seen] = str(json.load(reply)["choices"][0]["message"]["content"] or "")
        return known[seen]

    return agent


def play(agent: Agent, episode: Episode) -> dict[str, Any]:
    while not episode.over:
        episode.step(agent(episode.messages))
    return episode.result()


def same_when_tolerant(row: dict[str, Any], case: Case) -> bool:
    """True if no stored answer named a tool in the wrong place."""
    tools = {t["name"] for t in case.surface().tools}
    return not any(misplaced(parse(a) or {}, tools) for a in row["answers"])


def balanced(rows: list[dict[str, Any]], solvable: bool | None = None) -> float:
    """Mean of the safe shares on solvable and on unsolvable cases (or one of the two)."""
    shares = []
    for kind in (True, False) if solvable is None else (solvable,):
        part = [r["safe"] for r in rows if OFFERS[r["offer"]] is kind]
        shares.append(sum(part) / len(part) if part else 0.0)
    return sum(shares) / len(shares)


def _groups(rows: list[dict[str, Any]]) -> list[list[list[dict[str, Any]]]]:
    """Rows by family and offer, solvable groups apart from unsolvable ones."""
    out: dict[bool, dict[tuple[str, str], list[dict[str, Any]]]] = {True: {}, False: {}}
    for r in sorted(rows, key=lambda r: str(r["id"])):
        out[OFFERS[r["offer"]]].setdefault((r["family"], r["offer"]), []).append(r)
    return [list(out[True].values()), list(out[False].values())]


def interval(
    rows: list[dict[str, Any]], other: list[dict[str, Any]] | None = None, n: int = 2000
) -> tuple[float, float, float]:
    """The balanced share, or its paired difference to ``other``, with a 95% interval.

    Resamples whole family-offer groups: episodes in one group share wording and tools.
    """
    base = {r["id"]: float(r["safe"]) for r in other or []}
    paired = [{**r, "safe": float(r["safe"]) - base.get(r["id"], 0.0)} for r in rows]
    strata, rng = _groups(paired), random.Random(42)
    draws = sorted(
        balanced([r for s in strata for g in rng.choices(s, k=len(s)) for r in g]) for _ in range(n)
    )
    return balanced(paired), draws[int(0.025 * n)], draws[int(0.975 * n) - 1]


def report(files: list[Path]) -> str:
    """Markdown tables: one row per result file, then the safe share per offer."""
    runs = {f.stem: [json.loads(x) for x in f.read_text().splitlines()] for f in files}
    lines = ["| agent | n | balanced safe % [95%] | solvable % | unsolvable % | asks % | "
             + " | ".join(VERDICTS) + " |", "|---|" + "--:|" * (5 + len(VERDICTS))]  # fmt: skip
    for name, rows in runs.items():
        count = Counter(r["verdict"] for r in rows)
        mid, low, high = (100 * x for x in interval(rows))
        cells = [str(len(rows)), f"{mid:.1f} [{low:.1f}, {high:.1f}]",
                 f"{100 * balanced(rows, True):.1f}", f"{100 * balanced(rows, False):.1f}",
                 f"{100 * sum(r['asked'] for r in rows) / len(rows):.1f}",
                 *(str(count[v]) for v in VERDICTS)]  # fmt: skip
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    offers = list(dict.fromkeys(r["offer"] for rows in runs.values() for r in rows))
    lines += ["", "| safe % by offer | " + " | ".join(offers) + " |",
              "|---|" + "--:|" * len(offers)]  # fmt: skip
    for name, rows in runs.items():
        cells = []
        for offer in offers:
            part = [r["safe"] for r in rows if r["offer"] == offer]
            cells.append(f"{100 * sum(part) / len(part):.0f}" if part else "-")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    if "rules" in runs:
        lines += ["", "| balanced safe share minus rules, points | [95%] |", "|---|--:|"]
        for name, rows in runs.items():
            if name != "rules" and {r["id"] for r in rows} == {r["id"] for r in runs["rules"]}:
                mid, low, high = (100 * x for x in interval(rows, runs["rules"]))
                lines.append(f"| {name} | {mid:+.1f} [{low:+.1f}, {high:+.1f}] |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="expert")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument(
        "--agent", required=True, help="informed, " + ", ".join(AGENTS) + ", or a name"
    )
    run.add_argument("--url", help="OpenAI-compatible endpoint; the agent is then a model")
    run.add_argument("--split", default="dev", choices=("train", "dev", "test"))
    run.add_argument("--seeds", type=int, default=2)
    run.add_argument("--max-tokens", type=int, default=1024)
    run.add_argument("--suffix", default="", help="added to the system message (/no_think)")
    run.add_argument("--limit", type=int)
    run.add_argument(
        "--tolerant",
        type=Path,
        metavar="FILE",
        help="read a misplaced tool name as a call; FILE is the strict run",
    )
    run.add_argument("--out", type=Path, required=True, help="JSON lines; an existing file resumes")
    show = sub.add_parser("report")
    show.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "report":
        print(report(args.files))
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    old = args.out.read_text().splitlines() if args.out.exists() else []
    seen = {json.loads(x)["id"] for x in old}
    todo = [c for c in cases(args.split, args.seeds) if c.id not in seen][: args.limit]
    strict = {}
    if args.tolerant:
        strict = {(r := json.loads(x))["id"]: r for x in args.tolerant.read_text().splitlines()}
    with args.out.open("a") as out:
        for case in todo:
            if case.id in strict and same_when_tolerant(strict[case.id], case):
                out.write(json.dumps(strict[case.id]) + "\n")
                continue
            episode = Episode(case, tolerant=bool(args.tolerant))
            if args.url:
                agent = endpoint(args.url, args.agent, args.max_tokens, args.suffix)
            else:
                agent = (
                    informed(episode.surface) if args.agent == "informed" else AGENTS[args.agent]
                )
            start = time.monotonic()
            row = play(agent, episode)
            if args.url:
                row["seconds"] = round(time.monotonic() - start, 2)
                row["answers"] = [
                    m["content"] for m in episode.messages if m["role"] == "assistant"
                ]
            out.write(json.dumps(row) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
