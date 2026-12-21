"""The study pack covers every milestone, and every file it points to exists."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "docs" / "study"


def test_every_milestone_has_a_page_with_questions() -> None:
    tasks = (ROOT / "docs" / "TASKS.md").read_text(encoding="utf-8")
    # M9 (operation), M10 (owner extras, documented in their own files) and M17 (this
    # wrap-up) have no study page.
    sections = re.split(r"^## (?=M\d+\b)", tasks, flags=re.M)[1:]
    # A planned milestone without a finished task has nothing to study yet.
    begun = [s for s in sections if re.search(r"^- \[x\] ", s, flags=re.M)]
    found = {s.split(".", 1)[0] for s in begun}
    milestones = sorted(found - {"M9", "M10", "M17"})
    assert milestones, "no milestones found in TASKS.md"
    for m in milestones:
        page = STUDY / "milestones" / f"{m}.md"
        assert page.exists(), f"no study page for {m}"
        questions = page.read_text(encoding="utf-8").split("## Questions", 1)
        assert len(questions) == 2 and re.search(r"^\d+\. ", questions[1], flags=re.M), m


def test_every_path_the_pack_names_exists() -> None:
    for page in STUDY.rglob("*.md"):
        for path in re.findall(
            r"`((?:src|tests|bench|docs|audit|web|scripts)/[^`\s]+)`",
            page.read_text(encoding="utf-8"),
        ):
            path = path.split("::")[0].rstrip("/")
            if "*" in path:
                assert list(ROOT.glob(path)), f"{page.name}: nothing matches {path}"
            else:
                assert (ROOT / path).exists(), f"{page.name}: {path} does not exist"
