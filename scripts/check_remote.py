"""Refuse to push the private tree anywhere but the private repository (T187).

    python3 scripts/check_remote.py [remote]         # before every push (default: origin)
    python3 scripts/check_remote.py --public-tree    # in the public repository's CI

H14 renames this repository to `oncecall-dev` and then creates a public repository named
`oncecall`. From that moment GitHub no longer redirects the old address, so a clone made
before the rename pushes to the public repository. The private tree is recognised by
files the public export never produces (`PRIVATE_FILES`, `PRIVATE_DIRS`).

Default mode, exit 1 when the working tree is private and GitHub does not confirm that
the push target is a private repository: when it is public, and also when the answer
cannot be read. So it passes today (the private repository is still named `oncecall`),
fails for an old clone after H14, and passes for `oncecall-dev`, whatever the name: the
name alone proves nothing.

`--public-tree`: exit 1 when the working tree holds any private file, whatever the
remote; the public repository's job `private-tree-guard` runs it on every push.
Standard library only; `gh` is used for the visibility when it is installed.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_REPOSITORY = "oncecall-dev"
#: Files only the private tree has (the export leaves them out, `audit/export.toml`).
PRIVATE_FILES = ("audit/export.toml", "docs/HUMAN_TODO.md", "docs/LAUNCH_PLAN.md")
#: Folders only the private tree has (drafts that are never exported).
PRIVATE_DIRS = ("launch", "outreach")

#: Returns "private", "public" or "unknown" for "owner/name".
Visibility = Callable[[str], str]


def private_files(tree: Path) -> list[str]:
    """The private-only files and folders present in ``tree``."""
    found = [f for f in PRIVATE_FILES if (tree / f).is_file()]
    found += [f"{d}/" for d in PRIVATE_DIRS if (tree / d).is_dir() and any((tree / d).iterdir())]
    return found


def remote_url(tree: Path, remote: str) -> str | None:
    done = subprocess.run(
        ["git", "-C", str(tree), "remote", "get-url", remote], capture_output=True, text=True
    )
    return done.stdout.strip() if done.returncode == 0 else None


def repository(url: str) -> str | None:
    """``owner/name`` from a GitHub remote address (https, ssh or a proxied path)."""
    m = re.search(r"[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def github_visibility(full_name: str) -> str:
    """Ask GitHub through `gh`; "unknown" if that is not possible."""
    try:
        done = subprocess.run(
            ["gh", "api", f"repos/{full_name}"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if done.returncode != 0:
        return "unknown"
    try:
        return "private" if json.loads(done.stdout).get("private") else "public"
    except json.JSONDecodeError:
        return "unknown"


def check(tree: Path, remote: str = "origin", visibility: Visibility | None = None) -> list[str]:
    """Problems that forbid pushing ``tree`` to ``remote``; empty when the push is safe."""
    visibility = visibility or github_visibility
    found = private_files(tree)
    if not found:
        return []
    url = remote_url(tree, remote)
    if url is None:
        return [f"no remote named {remote!r}"]
    full = repository(url)
    if full is None:
        return [f"cannot read a repository name from the address of {remote!r}"]
    seen = visibility(full)
    if seen == "private":
        if full.split("/")[1] != PRIVATE_REPOSITORY:
            print(
                f"check_remote: {full} is private; after the rename (H14) it must be "
                f"{PRIVATE_REPOSITORY}",
                file=sys.stderr,
            )
        return []
    why = "is public" if seen == "public" else "could not be confirmed private"
    return [
        f"{remote} is {full}, which {why}, and this tree holds private files "
        f"({', '.join(found)}). Do not push. Point the clone at the private repository "
        f"(git remote set-url {remote} <address of {PRIVATE_REPOSITORY}>) or delete it, "
        "and tell the owner."
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tree", type=Path, default=ROOT, help="working tree to check")
    ap.add_argument("remote", nargs="?", help="the remote to push to (default: origin)")
    ap.add_argument("--remote", dest="remote_option", default="origin", help=argparse.SUPPRESS)
    ap.add_argument(
        "--public-tree", action="store_true", help="fail on any private file (public CI)"
    )
    args = ap.parse_args(argv)
    if args.public_tree:
        problems = [f"private file in the public repository: {f}" for f in
                    private_files(args.tree)]  # fmt: skip
    else:
        problems = check(args.tree, args.remote or args.remote_option)
    for p in problems:
        print(p)
    print(f"check_remote: {'REFUSED' if problems else 'OK'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
