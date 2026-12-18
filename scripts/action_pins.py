#!/usr/bin/env python3
"""Report, or refresh, the commit-pinned actions in the workflows (T194).

Every outside action is called as ``owner/name@<40-hex commit> # vX.Y.Z``. The owner
chose no Dependabot (2026-12-17), so the pins are refreshed by hand at each release:

    python3 scripts/action_pins.py            # list each action, its pin and the newest
    python3 scripts/action_pins.py --write    # rewrite pins that are behind

"Newest" is the newest release tag ``vX.Y.Z`` under the major version in use, read with
``git ls-remote --tags`` from the action's own repository; for an annotated tag, the
commit it points to. The major version never changes here. Needs network; not part of
``make check``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USES = re.compile(
    r"(?P<lead>uses:\s*)(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?P<path>/[^@\s]*)?"
    r"@(?P<sha>[0-9a-f]{40})\s+#\s+(?P<tag>v\d+\.\d+\.\d+)"
)
TAG = re.compile(r"^(?P<sha>[0-9a-f]{40})\trefs/tags/(?P<tag>v\d+\.\d+\.\d+)(?P<peeled>\^\{\})?$")


def files() -> list[Path]:
    """The workflows and `action.yml`."""
    found = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
    action = ROOT / "action.yml"
    return found + ([action] if action.exists() else [])


def pins(paths: list[Path]) -> dict[str, tuple[str, str]]:
    """Each pinned repository and its (commit, tag); fails if two pins of one disagree."""
    out: dict[str, tuple[str, str]] = {}
    for path in paths:
        for m in USES.finditer(path.read_text(encoding="utf-8")):
            pin = (m["sha"], m["tag"])
            if out.setdefault(m["repo"], pin) != pin:
                raise SystemExit(f"{m['repo']}: two different pins ({out[m['repo']]} and {pin})")
    return out


def newest(ls_remote: str, major: int) -> tuple[str, str] | None:
    """The newest ``vX.Y.Z`` tag of that major in `git ls-remote --tags` output, with
    the commit it names (the peeled commit for an annotated tag)."""
    commits: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in ls_remote.splitlines():
        m = TAG.match(line.strip())
        if m:
            (peeled if m["peeled"] else commits)[m["tag"]] = m["sha"]
    tags = [t for t in commits if int(t[1:].split(".")[0]) == major]
    if not tags:
        return None
    best = max(tags, key=lambda t: tuple(int(x) for x in t[1:].split(".")))
    return peeled.get(best, commits[best]), best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="rewrite pins that are behind")
    args = ap.parse_args(argv)
    paths = files()
    behind: dict[str, tuple[str, str, str, str]] = {}
    for repo, (sha, tag) in sorted(pins(paths).items()):
        out = subprocess.run(
            ["git", "ls-remote", "--tags", f"https://github.com/{repo}.git"],
            capture_output=True, text=True, check=True, timeout=120,
        ).stdout  # fmt: skip
        found = newest(out, int(tag[1:].split(".")[0]))
        if found is None:
            print(f"{repo}: no release tag under {tag.split('.')[0]}")
            continue
        state = "current" if found == (sha, tag) else f"behind: {found[1]} {found[0]}"
        print(f"{repo:<34} {tag:<9} {sha[:12]}  {state}")
        if found != (sha, tag):
            behind[repo] = (sha, tag, *found)
    if args.write and behind:
        for path in paths:
            text = path.read_text(encoding="utf-8")
            for repo, (sha, tag, new_sha, new_tag) in behind.items():
                text = text.replace(f"{repo}@{sha} # {tag}", f"{repo}@{new_sha} # {new_tag}")
            path.write_text(text, encoding="utf-8")
        print("rewritten; record each new pin in docs/SOURCES.md with the date")
    return 1 if behind and not args.write else 0


if __name__ == "__main__":
    sys.exit(main())
