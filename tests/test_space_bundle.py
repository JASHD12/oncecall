"""T112: the Space bundle has the Space's settings and refuses anything not public."""

from __future__ import annotations

import datetime as dt
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("space_bundle", ROOT / "scripts/space_bundle.py")
assert spec and spec.loader
sb = importlib.util.module_from_spec(spec)
sys.modules["space_bundle"] = sb
spec.loader.exec_module(sb)

TODAY = dt.date(2027, 1, 10)


def make_repo(root: Path, extra: dict[str, str] | None = None) -> Path:
    files = {
        "README.md": "# oncecall\n",
        "LICENSE": "MIT\n",
        "pyproject.toml": "[project]\nname='x'\n",
        "uv.lock": "",
        "src/oncecall/__init__.py": "",
        "audit/disclosure.toml": "",
        "audit/results/round3.json": "{}",
        "bench/results/2026-12-16/results.jsonl": "{}\n",
        "web/package.json": "{}",
        "docker/space.Dockerfile": "FROM scratch\n",
        "docs/PLAN.md": "not in the image\n",
        **(extra or {}),
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


def test_bundle_has_the_space_settings_and_only_what_the_image_needs(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    out = tmp_path / "bundle"
    assert sb.bundle(repo, out, TODAY) == []
    readme = (out / "README.md").read_text()
    assert readme.startswith("---\n") and "sdk: docker\n" in readme and "app_port: 7860" in readme
    assert "simulated" in readme and readme.rstrip().endswith("# oncecall")
    assert (out / "Dockerfile").read_text() == "FROM scratch\n"
    assert (out / "bench/results/2026-12-16/results.jsonl").exists()
    assert not (out / "docs").exists()


def test_bundle_refuses_a_secret(tmp_path: Path) -> None:
    key = "sk-ant-" + "x" * 30
    repo = make_repo(tmp_path / "repo", {"src/oncecall/bad.py": f"KEY = '{key}'\n"})
    problems = sb.bundle(repo, tmp_path / "bundle", TODAY)
    assert problems and not (tmp_path / "bundle").exists()


def test_the_real_image_files_are_in_the_bundle_list() -> None:
    dockerfile = (ROOT / "docker/space.Dockerfile").read_text()
    for path in ("pyproject.toml", "uv.lock", "LICENSE", "src", "audit/results", "web/"):
        assert path in dockerfile
        assert any(p.startswith(path.rstrip("/")) for p in sb.INCLUDE)
