"""T100: the public copy hides projects that may not be named yet (scripts/public_export.py)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from oncecall import site

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("public_export", ROOT / "scripts/public_export.py")
assert spec and spec.loader
pe = importlib.util.module_from_spec(spec)
sys.modules["public_export"] = pe
spec.loader.exec_module(pe)

# A made-up project, so this file itself names nothing real.
NAME = "zeta" + "-guard"
TODAY = dt.date(2027, 1, 10)

DISCLOSURE = f"""
[[project]]
name = "{NAME}"
status = "reported"
sent = "{{sent}}"
names = ["{NAME}", "zeta_guard"]

[[project]]
name = "openlib"
status = "no_defect"
names = ["openlib"]
"""

RULES = f"""
exclude = ["audit/export.toml"]

[[exclude_while_blocked]]
project = "{NAME}"
paths = ["audit/libraries/zeta_guard.py"]

[[details]]
project = "{NAME}"
terms = ["ZetaLock"]

[[bullet]]
project = "{NAME}"
text = "- **{{label}}.** Withheld."

[[sub]]
project = "{NAME}"
match = '^- {NAME} [\\d.]+, `(\\w+)`: .*$'
text = '- {{label}}, `\\1`: settings withheld'
"""

DOC = f"""# Libraries

```
library                           setting
{NAME} 1.2.0                   default
openlib 0.1.0                     default
```

- {NAME} 1.2.0, `default`: ZetaLock(path), lease 30 s
- **{NAME} 1.2.0.** It repeats when killed:
  the ZetaLock lease runs out.
- **openlib 0.1.0.** Safe.

See https://pypi.org/project/{NAME}/ and [the README](https://example.org/{NAME}#x).
"""


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def make_repo(root: Path, sent: str = "", extra: dict[str, str] | None = None) -> Path:
    files = {
        "LICENSE": "MIT\n",
        "SECURITY.md": "Report privately.\n",
        "CONTRIBUTING.md": "Welcome.\n",
        "CITATION.cff": "cff-version: 1.2.0\n",
        "README.md": "# x\n\n## How this was built\n\nBy hand.\n",
        "audit/disclosure.toml": DISCLOSURE.replace("{sent}", sent),
        "audit/export.toml": RULES,
        "audit/libraries/zeta_guard.py": "import zeta_guard\n",
        "audit/results/libraries.json": json.dumps(
            [
                {"adapter": "reference", "calls": ["ok"], "setting_note": "-"},
                {
                    "adapter": f"{NAME} 1.2.0",
                    "calls": ["refused: ZetaLock busy"],
                    "setting_note": "ZetaLock(path)",
                },
                {"adapter": "openlib 0.1.0", "calls": ["ok"], "setting_note": "default"},
            ]
        ),
        "docs/LIBRARIES.md": DOC,
        **(extra or {}),
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    return root


def test_hidden_project_is_relabelled_everywhere(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    rep = pe.export(repo, tmp_path / "out", TODAY)
    out = tmp_path / "out"
    assert rep.problems == []
    assert "audit/libraries/zeta_guard.py" in rep.left_out
    assert "audit/export.toml" in rep.left_out
    doc = (out / "docs/LIBRARIES.md").read_text()
    assert NAME not in doc and "ZetaLock" not in doc
    assert "- library A, `default`: settings withheld" in doc
    assert "- **library A.** Withheld." in doc
    assert "the ZetaLock lease" not in doc  # the bullet's continuation went with it
    assert "- **openlib 0.1.0.** Safe." in doc  # a project that may be named stays
    assert "(link withheld)" in doc and "example.org" not in doc
    # fixed-width table keeps its column
    table = [line for line in doc.splitlines() if line.startswith("library A ")]
    before = next(line for line in DOC.splitlines() if line.startswith(f"{NAME} 1.2.0 "))
    assert table and table[0].index("default") == before.index("default")
    rows = json.loads((out / "audit/results/libraries.json").read_text())
    hidden = next(r for r in rows if r["adapter"] == "library A")
    assert "ZetaLock" not in json.dumps(hidden)
    disclosure = (out / "audit/disclosure.toml").read_text()
    assert NAME not in disclosure and "openlib" in disclosure


def test_labels_match_the_site(tmp_path: Path) -> None:
    rows = json.loads((ROOT / "audit/results/libraries.json").read_text())
    assert pe.library_labels(rows) == site.library_names(rows)


@pytest.mark.parametrize(
    ("rel", "text"),
    [
        ("docs/notes/zeta_guard-notes.md", "nothing\n"),  # a path
        ("docs/other.md", "Unrelated, but ZetaLock is here.\n"),  # an identifying detail
    ],
)
def test_what_rules_miss_is_caught(tmp_path: Path, rel: str, text: str) -> None:
    repo = make_repo(tmp_path / "repo", extra={rel: text})
    rep = pe.export(repo, tmp_path / "out", TODAY)
    assert rep.problems, "the export must refuse"


def test_a_listed_exception_allows_one_term_in_one_file_and_is_reported(tmp_path: Path) -> None:
    rules = (
        RULES
        + """
[[details_allowed]]
file = "data/calendar.jsonl"
term = "ZetaLock"
reason = "a room name in test data"
"""
    )
    extra = {"audit/export.toml": rules, "data/calendar.jsonl": '{"room": "ZetaLock"}\n'}
    rep = pe.export(make_repo(tmp_path / "repo", extra=extra), tmp_path / "out", TODAY)
    assert not rep.problems
    assert rep.allowed == ["data/calendar.jsonl: 'ZetaLock' (a room name in test data)"]
    extra["data/other.jsonl"] = '{"room": "ZetaLock"}\n'
    rep = pe.export(make_repo(tmp_path / "repo2", extra=extra), tmp_path / "out2", TODAY)
    assert any("data/other.jsonl" in p for p in rep.problems), "only the listed file"


def test_a_name_inside_an_archive_is_caught(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    data = f"trace mentions {NAME}\n".encode()
    archive = repo / "bench/results/episodes.tar.gz"
    archive.parent.mkdir(parents=True)
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo("ep1/transcript.json")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    _git(repo, "add", "-A")
    rep = pe.export(repo, tmp_path / "out", TODAY)
    assert any("episodes.tar.gz" in p for p in rep.problems)


def test_after_the_wait_nothing_is_hidden(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", sent="2026-12-20")
    rep = pe.export(repo, tmp_path / "out", TODAY)  # 21 days later
    assert rep.problems == []
    doc = (tmp_path / "out/docs/LIBRARIES.md").read_text()
    assert doc == DOC
    assert (tmp_path / "out/audit/libraries/zeta_guard.py").exists()


def test_owner_parts_block_only_the_final_export(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", extra={"CITATION.cff": "author: (to fill)\n"})
    assert pe.export(repo, tmp_path / "a", TODAY).owner
    assert pe.export(repo, tmp_path / "b", TODAY).problems == []
    assert pe.export(repo, tmp_path / "c", TODAY, final=True).problems


def test_refuses_to_write_inside_the_repository(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    with pytest.raises(SystemExit):
        pe.export(repo, repo / "public", TODAY)


def test_private_folders_stay_out(tmp_path: Path) -> None:
    extra = {
        "audit/export.toml": RULES.replace(
            "exclude = [", 'exclude_dirs = ["outreach"]\nexclude = ['
        ),
        "outreach/notes.md": "draft\n",
        "outreachers.md": "kept: only the folder is private\n",
    }
    repo = make_repo(tmp_path / "repo", extra=extra)
    rep = pe.export(repo, tmp_path / "out", TODAY)
    assert "outreach/notes.md" in rep.left_out
    assert not (tmp_path / "out/outreach").exists()
    assert (tmp_path / "out/outreachers.md").exists()


def test_the_export_job_runs_only_in_the_private_repository() -> None:
    """The public copy has no export rules (audit/export.toml is left out), so CI's
    `public-export` job must not run there (it failed on the first public push)."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("\n  public-export:", 1)[1].split("\n    steps:", 1)[0]
    (cond,) = [x.strip() for x in job.splitlines() if x.startswith("    if: ")]
    assert "github.event.repository.private == true" in cond.removeprefix("if: ").split(" && ")
    assert "||" not in cond


def test_ci_does_not_spend_private_minutes_twice() -> None:
    """On `main` every other job runs only in the public repository, and a pull request
    always runs them all (docs/COSTS.md, 2026-12-31)."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    jobs = ci.split("\njobs:\n", 1)[1]
    rule = "if: github.event_name != 'push' || github.event.repository.private == false"
    assert jobs.count("\n    runs-on: ") == jobs.count(f"\n    {rule}\n") + 1
