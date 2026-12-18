"""scripts/check_remote.py: the private tree goes only to the private repository (T187)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_remote.py"
_spec = importlib.util.spec_from_file_location("check_remote", SCRIPT)
assert _spec and _spec.loader
cr = importlib.util.module_from_spec(_spec)
sys.modules["check_remote"] = cr
_spec.loader.exec_module(cr)


def repo(tmp_path: Path, name: str, private_tree: bool) -> Path:
    tree = tmp_path / f"{name}-{private_tree}"
    tree.mkdir()
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    url = f"https://github.com/someone/{name}.git"
    subprocess.run(["git", "-C", str(tree), "remote", "add", "origin", url], check=True)
    (tree / "README.md").write_text("x\n")
    if private_tree:
        (tree / "docs").mkdir()
        (tree / "docs" / "HUMAN_TODO.md").write_text("owner items\n")
    return tree


@pytest.mark.parametrize("name", ["oncecall-dev", "oncecall"])
@pytest.mark.parametrize("private_tree", [True, False])
@pytest.mark.parametrize("answer", ["private", "public", "unknown"])
def test_names_trees_and_answers(tmp_path, name, private_tree, answer):
    """A private tree goes only where GitHub says "private"; the name proves nothing."""
    asked: list[str] = []

    def stub(full: str) -> str:
        asked.append(full)
        return answer

    problems = cr.check(repo(tmp_path, name, private_tree), visibility=stub)
    refused = private_tree and answer != "private"
    assert bool(problems) is refused
    if private_tree:
        assert asked == [f"someone/{name}"]
    else:
        assert asked == []  # an exported tree may go anywhere
    if refused:
        assert "oncecall-dev" in problems[0] and "HUMAN_TODO" in problems[0]
        assert ("is public" if answer == "public" else "could not be confirmed") in problems[0]


def test_the_remote_is_an_argument(tmp_path, monkeypatch, capsys):
    tree = repo(tmp_path, "oncecall-dev", True)
    subprocess.run(
        ["git", "-C", str(tree), "remote", "add", "public", "https://github.com/someone/oncecall"],
        check=True,
    )
    monkeypatch.setattr(
        cr, "github_visibility", lambda full: "private" if "dev" in full else "public"
    )
    assert cr.main(["--tree", str(tree)]) == 0
    assert cr.main(["--tree", str(tree), "public"]) == 1
    assert "REFUSED" in capsys.readouterr().out


def test_every_private_marker_counts(tmp_path):
    tree = repo(tmp_path, "oncecall", False)
    (tree / "audit").mkdir()
    (tree / "audit" / "export.toml").write_text("exclude = []\n")
    (tree / "launch").mkdir()
    (tree / "launch" / "post.md").write_text("draft\n")
    assert cr.private_files(tree) == ["audit/export.toml", "launch/"]
    assert cr.main(["--tree", str(tree), "--public-tree"]) == 1


def test_addresses():
    ssh = "git" + "@" + "github.com:o/oncecall-dev.git"  # split: not an e-mail address
    assert cr.repository(ssh) == "o/oncecall-dev"
    assert cr.repository("http://proxy@127.0.0.1:9/git/o/oncecall") == "o/oncecall"
    assert cr.repository("https://github.com/o/oncecall/") == "o/oncecall"


PRIVATE = pytest.mark.skipif(
    not (ROOT / "audit" / "export.toml").exists(), reason="the private tree only"
)


@PRIVATE
def test_the_markers_are_what_the_export_leaves_out():
    import tomllib

    rules = tomllib.loads((ROOT / "audit" / "export.toml").read_text(encoding="utf-8"))
    assert set(cr.PRIVATE_FILES) <= set(rules["exclude"])
    assert set(cr.PRIVATE_DIRS) <= set(rules["exclude_dirs"])


@PRIVATE
def test_the_export_contains_the_public_job_and_no_private_file(tmp_path):
    import datetime as dt

    spec = importlib.util.spec_from_file_location("pe_t187", ROOT / "scripts/public_export.py")
    assert spec and spec.loader
    pe = importlib.util.module_from_spec(spec)
    sys.modules["pe_t187"] = pe
    spec.loader.exec_module(pe)

    out = tmp_path / "public" / "oncecall"
    rep = pe.export(ROOT, out, dt.date.today())
    assert rep.problems == []  # also: nothing in this tree blocks the public copy
    assert cr.private_files(out) == []
    job = (out / ".github" / "workflows" / "private-tree-guard.yml").read_text()
    assert "github.event.repository.private == false" in job
    assert "check_remote.py --public-tree" in job
    assert "issues" in job


def test_this_tree_is_one_of_the_two_kinds():
    """The private tree has every private file; an exported tree (public CI) has none."""
    found = cr.private_files(ROOT)
    if (ROOT / "audit" / "export.toml").exists():
        assert set(cr.PRIVATE_FILES) <= set(found)
    else:
        assert found == []
