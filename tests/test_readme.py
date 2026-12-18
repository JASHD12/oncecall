"""Every number in the README comes from a source: the generated block from the stored
results, every other count in the prose from the code or result file it describes."""

from __future__ import annotations

import contextlib
import io
import json
import re
import tomllib
import typing

from oncecall import cli, site
from oncecall.check.mcp_check import Outcome
from oncecall.check.run import ClientName
from oncecall.faults.injector import Fault
from oncecall.harness.cases import CASES
from oncecall.world.services import ServiceMode

WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}  # fmt: skip


def _load(rel: str) -> typing.Any:
    return json.loads((site.ROOT / rel).read_text(encoding="utf-8"))


def _check_fault_choices() -> list[str]:
    """The --fault choices of `oncecall check`, read from its help text."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
        cli.main(["check", "--help"])
    found = re.search(r"--fault \{([^}]*)\}", out.getvalue())
    assert found, out.getvalue()
    return found.group(1).split(",")


def _prose() -> str:
    text = site.README.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.S)  # code and sample output
    text = re.sub(r"(?m)^\[?!\[.*$", "", text)  # badges and images (test_badges)
    blocks = (site.START, site.END), (site.OVERHEAD_START, site.OVERHEAD_END), (
        site.NEIGHBOURS_START, site.NEIGHBOURS_END)  # fmt: skip
    for start, end in blocks:
        text = re.sub(re.escape(start) + ".*?" + re.escape(end), "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)  # inline code: commands, flags, file names
    text = re.sub(r"\([^)]*\.(md|json|yml|toml)\)", "", text)  # link targets
    text = re.sub(r"(?m)^\d+\. ", "", text)  # list numbering
    text = re.sub(r"\b(502|504)\b", "", text)  # HTTP status codes, not counts
    text = re.sub(r"\b\d+\.x\b", "", text)  # version series such as 1.x
    text = re.sub(r"\b(Haiku|Sonnet|Opus) \d+(\.\d+)?", "", text)  # model names
    return re.sub(r"\s+", " ", text)


def _sources() -> dict[str, int]:
    """Each phrase with a count in the prose, and the count its source gives."""
    bench = tomllib.loads((site.ROOT / "bench/bench.toml").read_text(encoding="utf-8"))
    r3 = _load("audit/results/round3.json")
    return {
        "four modes": len(ServiceMode),
        "eight faults": len(Fault),
        "two scripted clients": len(typing.get_args(ClientName)),
        "three official reference servers": len(_load("audit/results/round1.json")["targets"]),
        "ten servers": len(_load("audit/results/round2.json")["targets"]),
        "next three eligible servers": sum(1 for t in r3["targets"] if "carried_from" not in t)
        if any("carried_from" in t for t in r3["targets"])
        else len(r3["targets"]) - len(_load("audit/results/round2.json")["targets"]),
        "three adapters": len(bench["adapter"]),
        "four conditions": len(bench["conditions"]),
        "five hard cases": len(CASES),
        "two harder cases": len(_check_fault_choices()),
        "in four parts": 4,  # the numbered list that follows it
        "two requests in flight": 2,  # the definition of a concurrent duplicate
        "four results": len(Outcome),
        "Round 1": 1,
        "Round 2": 2,
        "Round 3": 3,
        "round 2": 2,
    }


def test_generated_block_matches_the_results() -> None:
    text = site.README.read_text(encoding="utf-8")
    data = site.build()
    assert site.readme_block(data) in text, "README is stale: run `oncecall site-data`"
    assert site.overhead_block(data) in text, "README is stale: run `oncecall site-data`"
    assert site.neighbours_block(data) in text, "README is stale: run `oncecall site-data`"


def test_what_each_tool_checks_has_its_sources() -> None:
    """T189: each row of the table has a line in docs/SOURCES.md that carries its link,
    the date it was read and its release date; the two libraries under H12 have no row."""
    import tomllib

    raw = tomllib.loads(site.NEIGHBOURS.read_text(encoding="utf-8"))
    sources = (site.ROOT / "docs" / "SOURCES.md").read_text(encoding="utf-8").splitlines()
    names = {t["name"] for t in raw["tool"]}
    assert {"oncecall", "SafeSink", "IdempotencyBench", "mcp-retry-repro", "MCP Inspector",
            "MCP conformance suite"} <= names  # fmt: skip
    for tool in raw["tool"]:
        lines = [s for s in sources if s.startswith("| " + tool["source"])]
        assert len(lines) == 1, f"{tool['name']}: no single SOURCES line for {tool['source']!r}"
        line = lines[0]
        assert line.rstrip().endswith(f"| {tool['read']} |"), f"{tool['name']}: read date"
        if tool["link"]:
            assert re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", tool["link"])
            assert tool["link"] in line, f"{tool['name']}: link not in its source line"
        if tool["release_date"]:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", tool["release_date"])
            assert tool["release_date"] in line, f"{tool['name']}: release date not in SOURCES"
    path = site.ROOT / "audit" / "disclosure.toml"
    projects = tomllib.loads(path.read_text())["project"] if path.exists() else []
    reported = [n.lower() for p in projects if p["status"] == "reported" for n in p["names"]]
    table = site.NEIGHBOURS.read_text(encoding="utf-8").lower()
    assert not [n for n in reported if n in table]


def test_every_count_in_the_prose_has_a_checked_source() -> None:
    prose = _prose()
    sources = _sources()
    for phrase, value in sources.items():
        if phrase in prose:
            n = re.search(r"\b(\d+|" + "|".join(WORDS) + r")\b", phrase)
            assert n is not None
            stated = int(n.group(1)) if n.group(1).isdigit() else WORDS[n.group(1)]
            assert stated == value, f"README says {phrase!r}; the source gives {value}"
    covered = prose
    for phrase in sources:
        covered = covered.replace(phrase, "")
    pattern = r"\b(\d+(?:\.\d+)?|" + "|".join(WORDS) + r")\b"
    left = [m.group(0) for m in re.finditer(pattern, covered, flags=re.I)]
    # "one" is an article here ("one effect", "one key"), not a measurement.
    left = [x for x in left if x.lower() != "one"]
    assert not left, f"numbers in the README without a checked source: {left}"


def test_what_the_try_it_section_names_exists() -> None:
    """Rule 10: name a thing only if it runs. Each one has its file, target or page."""
    text = site.README.read_text(encoding="utf-8")
    section = text.split("## Try it", 1)[1].split("\n## ", 1)[0]
    for rel in ("action.yml", "docker/space.Dockerfile", "docs/OPERATIONS.md", "docs/COSTS.md",
                "web/app/explore/page.tsx", "web/components/Practice.tsx"):  # fmt: skip
        assert (site.ROOT / rel).exists(), rel
    makefile = (site.ROOT / "Makefile").read_text(encoding="utf-8")
    assert "make dataset" in section and "\ndataset:" in makefile
    # Deployed and uploaded on 2026-12-18 (T116, T131): the section links both addresses.
    urls = tomllib.loads((site.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "urls"
    ]
    assert urls["Demo"] in section and urls["Dataset"] in section
    assert "not deployed yet" not in text and "not uploaded yet" not in text


def test_badges_state_what_the_project_declares() -> None:
    """The first screen's badges (T174): CI of this repository, its Python, its licence."""
    text = site.README.read_text(encoding="utf-8")
    project = tomllib.loads((site.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    floor = re.fullmatch(r">=(\d+\.\d+)", project["requires-python"])
    assert floor, project["requires-python"]
    assert (
        f"![Python {floor.group(1)}+](https://img.shields.io/badge/python-{floor.group(1)}%2B"
        in text
    )
    assert f"badge/licence-{project['license']}-" in text
    repo = re.search(r"github\.com/([^/]+/[^/]+)", next(iter(project["urls"].values())))
    assert repo and f"https://github.com/{repo.group(1)}/actions/workflows/ci.yml/badge.svg" in text
    assert (site.ROOT / ".github" / "workflows" / "ci.yml").exists()


def test_the_recording_is_made_from_a_real_run() -> None:
    """docs/media/terminal.svg comes from scripts/record_terminal.py, never by hand."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("rt", site.ROOT / "scripts/record_terminal.py")
    assert spec and spec.loader
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    assert rt.main(["--check"]) == 0, "run `uv run python scripts/record_terminal.py`"
    assert "docs/media/terminal.svg" in site.README.read_text(encoding="utf-8")


def test_demo_and_dataset_links_come_from_one_place() -> None:
    """T131: the README and the site link the demo and the dataset named in
    ``[project.urls]``; the site data carries the same addresses."""
    urls = tomllib.loads((site.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "urls"
    ]
    readme = site.README.read_text(encoding="utf-8")
    for key in ("Demo", "Dataset"):
        assert urls[key] in readme, key
    facts = site.project()
    assert facts["demo"] == urls["Demo"]
    assert facts["dataset"] == urls["Dataset"]
    stored = json.loads((site.ROOT / "web" / "data" / "site.json").read_text(encoding="utf-8"))
    assert stored["project"]["dataset"] == urls["Dataset"]
