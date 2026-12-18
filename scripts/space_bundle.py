"""Build the folder that is uploaded to the Hugging Face Space (docs/HANDOVER.md, T112).

    python3 scripts/space_bundle.py --out bundle

Run in the public repository (the public copy, docs/PUBLIC_COPY.md). The bundle is what
the Space builds: `Dockerfile` (from `docker/space.Dockerfile`), a `README.md` whose
front matter configures the Space, and the files the image copies. Before writing it
checks every file with the publication check (names that may not be public yet,
secrets, e-mail addresses, local paths) and stops on any finding. Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import importlib.util
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

#: What the image copies (docker/space.Dockerfile), and what is left out of it.
INCLUDE = [
    "pyproject.toml",
    "uv.lock",
    "LICENSE",
    "src/**",
    "audit/results/**",
    "audit/targets/**",  # package data of the wheel (T170)
    "bench/results/*/results.jsonl",
    "bench/results/*/NOTES.md",
    "web/**",
]
SKIP = [
    "web/node_modules/**",
    "web/out/**",
    "web/.next/**",
    "web/test-results/**",
    "**/__pycache__/**",
]

FRONT_MATTER = """---
title: oncecall
emoji: 🔁
colorFrom: gray
colorTo: blue
sdk: docker
app_port: 7860
short_description: Does a retried AI-agent tool call repeat its side effect?
pinned: true
tags:
  - mcp
  - agents
  - idempotency
  - reliability
---

"""

SPACE_NOTE = """> **This Space is a research demo.** Every service in it is simulated; no real
> payment, order or message is ever made. Nothing here is advice. The disk of this Space is not
> persistent: a restart forgets stored runs, so a shared trace link can stop working.
> Built on {date} from the public repository; the code and results are there.

"""


def _publish_check() -> Any:
    path = ROOT / "scripts" / "publish_check.py"
    spec = importlib.util.spec_from_file_location("publish_check", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publish_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def _wanted(rel: str) -> bool:
    if any(fnmatch.fnmatch(rel, pat) for pat in SKIP):
        return False
    return any(fnmatch.fnmatch(rel, pat) for pat in INCLUDE)


def bundle(root: Path, out: Path, today: dt.date) -> list[str]:
    """Write the bundle; return the problems found (nothing is written if any)."""
    pc = _publish_check()
    names = pc.blocked_names(pc.load_projects(root), today)
    files = [rel for rel in pc.tracked_files(root) if _wanted(rel)]
    readme = (root / "README.md").read_text(encoding="utf-8")
    texts = {"README.md": FRONT_MATTER + SPACE_NOTE.format(date=today.isoformat()) + readme}
    problems: list[str] = []
    for rel in files:
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if rel not in pc.SKIP_SCAN:
            problems += [str(p) for p in pc.scan_text(rel, text, names)]
    problems += [str(p) for p in pc.scan_text("README.md", texts["README.md"], names)]
    if problems:
        return problems
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for rel in files:
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dst)
    shutil.copy2(root / "docker" / "space.Dockerfile", out / "Dockerfile")
    (out / ".dockerignore").write_text("web/node_modules\nweb/out\nweb/.next\n", encoding="utf-8")
    for rel, text in texts.items():
        (out / rel).write_text(text, encoding="utf-8")
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--today", type=dt.date.fromisoformat, help="date to check against")
    args = ap.parse_args()
    problems = bundle(ROOT, args.out, args.today or dt.date.today())
    for p in problems:
        print(p)
    if problems:
        print("space-bundle: refused")
        return 1
    n = sum(1 for p in args.out.rglob("*") if p.is_file())
    print(f"space-bundle: {args.out} ({n} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
