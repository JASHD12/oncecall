"""Every outside action is called by a full commit id (T194).

A tag can be moved or deleted by whoever controls the action's repository; a 40-character
commit id cannot. The test runs in the working copy and in the public copy.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(?P<ref>\S+)(?P<rest>.*)$")
PINNED = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
COMMENT = re.compile(r"^\s+#\s+v\d+\.\d+\.\d+\s*$")


def _files() -> list[Path]:
    files = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
    action = ROOT / "action.yml"
    return files + ([action] if action.exists() else [])


def unpinned(text: str) -> list[str]:
    """Return the ``uses:`` lines that are neither a local path nor pinned by commit id."""
    bad = []
    for line in text.splitlines():
        match = USES.match(line)
        if not match:
            continue
        ref = match["ref"].strip("'\"")
        if ref.startswith("./"):
            continue
        if not PINNED.match(ref) or not COMMENT.match(match["rest"]):
            bad.append(line.strip())
    return bad


def test_the_checker_tells_a_tag_from_a_commit() -> None:
    sha = "3d3c42e5aac5ba805825da76410c181273ba90b1"
    assert unpinned(f"      - uses: actions/checkout@{sha} # v7.0.1\n") == []
    assert unpinned("      - uses: ./\n") == []
    assert unpinned("      - uses: actions/checkout@v7\n") == ["- uses: actions/checkout@v7"]
    assert unpinned(f"      - uses: actions/checkout@{sha[:12]} # v7.0.1\n")
    assert unpinned(f"      - uses: actions/checkout@{sha}\n"), "the version comment is required"
    assert unpinned("        uses: pypa/gh-action-pypi-publish@release/v1\n")


def test_every_outside_action_is_pinned_by_commit_id() -> None:
    files = _files()
    assert files, "no workflow files found"
    found = {str(f.relative_to(ROOT)): unpinned(f.read_text()) for f in files}
    assert {name: lines for name, lines in found.items() if lines} == {}


def _script():  # type: ignore[no-untyped-def]
    import importlib.util

    spec = importlib.util.spec_from_file_location("action_pins", ROOT / "scripts/action_pins.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_refresh_script_reads_every_pin_once() -> None:
    """T194: with no Dependabot, scripts/action_pins.py refreshes the pins by hand."""
    found = _script().pins(_files())
    assert len(found) == 9
    assert "cloudflare/wrangler-action" in found
    assert all(len(sha) == 40 for sha, _ in found.values())


def test_newest_release_takes_the_peeled_commit_and_keeps_the_major() -> None:
    a, b, c, d = "a" * 40, "b" * 40, "c" * 40, "d" * 40
    out = "\n".join([
        f"{a}\trefs/tags/v7", f"{b}\trefs/tags/v7.0.9", f"{c}\trefs/tags/v7.0.10",
        f"{d}\trefs/tags/v7.0.10^{{}}", f"{a}\trefs/tags/v8.0.0", f"{a}\trefs/tags/v7.1.0-rc1",
    ])  # fmt: skip
    assert _script().newest(out, 7) == (d, "v7.0.10")
    assert _script().newest(out, 6) is None
