#!/usr/bin/env python3
"""Run the field guide's example servers through `oncecall check` (T175).

    uv run python scripts/guide_examples.py     # make guide-examples; CI job guide-examples

Each pattern in `examples/guide/guide.toml` has a failing and a fixed server. Each is
checked over stdio with its config, and the result must be the one declared there.
Exit 1 if any differs.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "examples" / "guide"
MAX_LINES = 40
CLI = "import sys; from oncecall.cli import main; sys.exit(main())"


def examples() -> list[dict[str, object]]:
    """The declared examples, one entry per server."""
    found = []
    for ex in tomllib.loads((GUIDE / "guide.toml").read_text(encoding="utf-8"))["example"]:
        folder = GUIDE / str(ex["pattern"])
        for variant in ("failing", "fixed"):
            own = folder / f"{variant}.toml"
            found.append(
                {
                    "pattern": ex["pattern"],
                    "variant": variant,
                    "server": folder / f"{variant}.py",
                    "config": own if own.exists() else folder / "oncecall.toml",
                    "strict": bool(ex.get("strict", False)),
                    "expect": ex[variant],
                }
            )
    return found


def run(ex: dict[str, object]) -> str:
    """The result `oncecall check` gives for one example server."""
    cmd = [sys.executable, "-c", CLI, "check", "--json", "--timeout", "20"]
    cmd += [
        "--stdio",
        shlex.join([sys.executable, str(ex["server"])]),
        "--config",
        str(ex["config"]),
    ]
    if ex["strict"]:
        cmd.append("--strict")
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=120)
    try:
        return str(json.loads(done.stdout)["result"])
    except (json.JSONDecodeError, KeyError):
        return f"no JSON (exit {done.returncode}): {done.stderr.strip()[-300:]}"


def main() -> int:
    bad = 0
    for ex in examples():
        lines = len(Path(str(ex["server"])).read_text(encoding="utf-8").splitlines())
        got = run(ex)
        ok = got == ex["expect"] and lines <= MAX_LINES
        bad += not ok
        flag = " --strict" if ex["strict"] else ""
        print(
            f"{'ok ' if ok else 'BAD'} {ex['pattern']:<22} {ex['variant']:<8} "
            f"expected {ex['expect']:<13} got {got}{flag} ({lines} lines)"
        )
    print(f"guide examples: {'all as declared' if not bad else f'{bad} differ'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
