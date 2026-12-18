"""scripts/publish_check.py: what blocks making the repository public (H11)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "publish_check.py"
_spec = importlib.util.spec_from_file_location("publish_check", SCRIPT)
assert _spec and _spec.loader
pc = importlib.util.module_from_spec(_spec)
sys.modules["publish_check"] = pc
_spec.loader.exec_module(pc)

FAKE_KEY = "sk-ant-" + "x" * 24  # built at run time so this file holds no key-shaped text


def project(sent: str) -> list[dict[str, object]]:
    return [{"name": "libx", "status": "reported", "sent": sent, "names": ["libx", "lib_x"]},
            {"name": "liby", "status": "no_defect", "names": ["liby"]}]  # fmt: skip


def test_names_wait_for_sending_and_14_days():
    today = dt.date(2027, 1, 2)
    assert "libx" in pc.blocked_names(project(""), today)
    assert "lib_x" in pc.blocked_names(project("2026-12-20"), today)
    assert pc.blocked_names(project("2026-12-20"), dt.date(2027, 1, 3)) == {}
    assert "liby" not in pc.blocked_names(project(""), today)


def test_scan_text_kinds():
    personal = "someone" + "@" + "gmail.com"  # built here so the repository holds none
    text = f"key {FAKE_KEY}\nmail {personal}\nok a@example.org noreply@anthropic.com\n"
    text += "bad " + "/home/" + "alice/x\nfine {backend}/root/c.txt\n"
    kinds = sorted(p.kind for p in pc.scan_text("f", text, {}))
    assert kinds == ["email", "path", "secret"]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=noreply@example.org", *args],
                   cwd=repo, check=True, capture_output=True)  # fmt: skip


def make_repo(tmp: Path) -> Path:
    repo = tmp / "r"
    (repo / "audit").mkdir(parents=True)
    (repo / "audit" / "disclosure.toml").write_text(
        '[[project]]\nname = "libx"\nstatus = "reported"\nsent = ""\nnames = ["libx"]\n'
    )
    (repo / "README.md").write_text("# r\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "libx_notes.md").write_text("nothing here\n")
    git(repo, "init", "-q")
    (repo / "leak.txt").write_text(f"{FAKE_KEY}\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "one")
    (repo / "leak.txt").unlink()
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "two")
    return repo


def test_run_finds_everything_that_blocks(tmp_path):
    repo = make_repo(tmp_path)
    problems = pc.run(repo, today=dt.date(2027, 1, 1))
    kinds = {(p.kind, p.where) for p in problems}
    assert ("name", "docs/libx_notes.md") in kinds  # the name in a path counts
    assert ("owner", "README.md") in kinds
    assert {f for k, f in kinds if k == "missing"} == set(pc.REQUIRED)
    # the key was removed again, but it is still in the history
    assert any(k == "secret" and w.startswith("history") for k, w in kinds)


def test_ready_repo_passes(tmp_path):
    repo = tmp_path / "ok"
    (repo / "audit").mkdir(parents=True)
    (repo / "audit" / "disclosure.toml").write_text("")
    (repo / "README.md").write_text("# ok\n\n## How this was built\n\nBy hand.\n")
    for f in pc.REQUIRED:
        (repo / f).write_text("filled\n")
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "ok")
    assert pc.run(repo, today=dt.date(2027, 1, 1)) == []
