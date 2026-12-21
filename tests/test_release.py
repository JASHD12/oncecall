"""The release pipeline (T171): one version source, checksums, and no early install line."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release_version.py"
spec = importlib.util.spec_from_file_location("release_version", SCRIPT)
assert spec and spec.loader
rv = importlib.util.module_from_spec(spec)
sys.modules["release_version"] = rv
spec.loader.exec_module(rv)


def _project(tmp_path: Path, version: str = "0.1.0", authors: str = "A. Owner") -> Path:
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "oncecall-mcp"\nversion = "{version}"\n'
        f'authors = [{{name = "{authors}"}}]\n'
    )
    return tmp_path


def test_the_tag_must_name_the_version(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert rv.check_tag("v0.1.0", root) == "0.1.0"
    with pytest.raises(SystemExit, match="does not match"):
        rv.check_tag("v0.1.1", root)
    with pytest.raises(SystemExit, match="does not match"):
        rv.check_tag("0.1.0", root)


def test_an_owner_placeholder_stops_the_release(tmp_path: Path) -> None:
    root = _project(tmp_path, authors="OWNER NAME (to fill)")
    with pytest.raises(SystemExit, match="H15"):
        rv.version(root)


def test_notes_carry_a_checksum_per_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "oncecall_mcp-0.1.0-py3-none-any.whl").write_bytes(b"wheel")
    (dist / "oncecall_mcp-0.1.0.tar.gz").write_bytes(b"sdist")
    (dist / ".gitignore").write_text("*")
    text = rv.notes(dist, root)
    assert "uvx oncecall-mcp@0.1.0 demo" in text
    assert f"{hashlib.sha256(b'wheel').hexdigest()}  oncecall_mcp-0.1.0-py3-none-any.whl" in text
    assert f"{hashlib.sha256(b'sdist').hexdigest()}  oncecall_mcp-0.1.0.tar.gz" in text
    assert ".gitignore" not in text


def _jobs(text: str) -> dict[str, str]:
    """Each job's block of release.yml, by name (the repository has no YAML parser)."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def test_the_workflow_publishes_without_tokens_and_waits_for_the_owner() -> None:
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    jobs = _jobs(text)
    assert "\npermissions:\n  contents: read\n" in text.split("\njobs:\n", 1)[0]
    assert "github.event.repository.private == false" in jobs["build"]
    # The one-click release: only the tag job may write, and it only tags and dispatches.
    assert "contents: write" in jobs["tag"] and "inputs.release" in jobs["tag"]
    assert "refs/heads/main" in jobs["tag"]
    assert 'gh workflow run release.yml --ref "v$v"' in jobs["tag"]
    assert "inputs.release" in jobs["build"]
    assert {n for n, j in jobs.items() if "id-token: write" in j} == {"testpypi", "pypi"}
    assert "environment:\n      name: testpypi\n" in jobs["testpypi"]
    assert "environment:\n      name: pypi\n" in jobs["pypi"]
    assert "if: github.ref_type == 'tag'\n" in jobs["pypi"]
    assert "testpypi-install" in jobs["pypi"]
    assert "password" not in text and "secrets." not in text
    uses = re.findall(r"uses: (pypa/gh-action-pypi-publish@.*)", text)
    assert len(uses) == 2
    for use in uses:  # a release, pinned by its commit id (T194)
        pattern = r"pypa/gh-action-pypi-publish@[0-9a-f]{40} # v\d+\.\d+\.\d+"
        assert re.fullmatch(pattern, use.strip()), use


def test_the_written_changes_go_into_the_notes(tmp_path: Path) -> None:
    root = _project(tmp_path, "0.1.1")
    folder = root / "docs" / "release-notes"
    folder.mkdir(parents=True)
    (folder / "0.1.1.md").write_text("What 0.1.0 got wrong.\n")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "x.whl").write_bytes(b"wheel")
    text = rv.notes(dist, root)
    assert text.startswith("oncecall 0.1.1.\n\nWhat 0.1.0 got wrong.\n\n```bash\n")


def test_the_version_in_pyproject_has_written_notes() -> None:
    assert (ROOT / "docs" / "release-notes" / f"{rv.version(ROOT)}.md").exists()


def test_readme_shows_no_install_from_pypi_before_a_verified_release() -> None:
    table = (ROOT / "docs" / "RELEASES.md").read_text().split("## Verified releases", 1)[1]
    verified = re.findall(r"^\| (\d+\.\d+\.\d+) \|", table, re.M)
    readme = (ROOT / "README.md").read_text()
    install = r"(?:pip install|uvx|uv tool install) (?:-U )?oncecall(?:-mcp)?\b(?:@|==)?([\d.]*)"
    from_pypi = re.findall(install, readme)
    if not verified:
        assert not from_pypi, "README installs from PyPI before a verified release"
    else:
        assert all(v in verified for v in from_pypi if v), (from_pypi, verified)
