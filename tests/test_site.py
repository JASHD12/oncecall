"""The site's data file is generated from the stored results, never edited by hand."""

from __future__ import annotations

import json

from oncecall import site


def test_committed_site_data_matches_a_fresh_build() -> None:
    committed = json.loads(site.OUT.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(site.build())), (
        "web/data/site.json is stale: run `uv run oncecall site-data`"
    )


def test_libraries_are_anonymous_by_default() -> None:
    data = site.build()
    names = {r["library"] for r in data["libraries"]["rows"]}
    assert names <= {"reference"} | {f"library {c}" for c in "ABCDE"}
    named = {r["library"] for r in site.build(name_libraries=True)["libraries"]["rows"]}
    assert named - {"reference"}, "named build shows the real names"
    # The public copy (scripts/public_export.py) stores a hidden project under its label
    # already, so only the projects that may be named appear by name there.
    stored = {r["adapter"] for r in json.loads((site.ROOT / site.SOURCES["libraries"]).read_text())}
    assert {n for n in named if n.startswith("library ")} <= stored


def test_numbers_come_from_the_results() -> None:
    d = site.build()
    assert d["audit"]["summary"]["cases"] == 50
    assert d["frameworks"]["repeated"] == sum(
        1 for r in d["frameworks"]["rows"] if r["effects"] > 1
    )


def test_reviewer_page_links_only_to_files_that_exist() -> None:
    import re

    page = (site.ROOT / "web" / "app" / "review" / "page.tsx").read_text(encoding="utf-8")
    paths = re.findall(r'path: "([^"]+)"', page) + re.findall(r'file\("([^"]+)"\)', page)
    assert len(paths) > 10
    for p in paths:
        assert (site.ROOT / p).exists(), p


def test_project_facts_come_from_the_repository() -> None:
    p = site.build()["project"]
    assert p["repository"].startswith("https://github.com/")
    assert "check" in p["ci_jobs"] and "public-export" in p["ci_jobs"]
