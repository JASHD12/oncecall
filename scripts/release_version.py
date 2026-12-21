#!/usr/bin/env python3
"""The release's one version source is `pyproject.toml` (T171).

    release_version.py                 print the version; fail on owner placeholders
    release_version.py --tag v0.1.0    fail unless the tag is "v" + the version
    release_version.py --notes dist    print release notes with SHA-256 checksums

Used by `.github/workflows/release.yml`; standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = "(to fill)"


def version(root: Path = ROOT) -> str:
    """The version in pyproject.toml; refuses a file that still holds an owner placeholder."""
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    if PLACEHOLDER in text:
        raise SystemExit(f"pyproject.toml still says {PLACEHOLDER!r} (H15): no release")
    return str(tomllib.loads(text)["project"]["version"])


def check_tag(tag: str, root: Path = ROOT) -> str:
    """The version, if `tag` names it; otherwise SystemExit."""
    v = version(root)
    if tag != f"v{v}":
        raise SystemExit(f"tag {tag} does not match the version in pyproject.toml ({v})")
    return v


def notes(dist: Path, root: Path = ROOT) -> str:
    """Release notes: the version, what changed (docs/release-notes/), how to install it,
    and a SHA-256 for every file."""
    v = version(root)
    files = sorted(p for p in dist.iterdir() if p.suffix in {".whl", ".gz"})
    if not files:
        raise SystemExit(f"no wheel or sdist in {dist}")
    written = root / "docs" / "release-notes" / f"{v}.md"
    changes = "Changes: see the commits since the previous tag."
    if written.exists():
        changes = "\n\n" + written.read_text(encoding="utf-8").strip()
    lines = [
        f"oncecall {v}. {changes}".replace(". \n", ".\n"),
        "",
        "```bash",
        f"uvx oncecall-mcp@{v} demo",
        "```",
        "",
        "SHA-256 of the files on PyPI and attached here:",
        "",
        "```",
    ]
    lines += [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in files]
    lines += ["```", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--tag", help="the pushed tag, e.g. v0.1.0")
    ap.add_argument("--notes", type=Path, metavar="DIST", help="print release notes for DIST")
    a = ap.parse_args(argv)
    if a.notes:
        sys.stdout.write(notes(a.notes))
    else:
        print(check_tag(a.tag) if a.tag else version())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
