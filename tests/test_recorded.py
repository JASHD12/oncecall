"""The site's recorded runs (T185): built, complete, and equal to live scripted runs."""

from __future__ import annotations

import itertools
import json
import re
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from oncecall import site
from oncecall.api.app import create_app
from oncecall.api.playground import FAULT_CHOICES, OFFERS, PROTECTIONS, SCENARIO_CHOICES

ROOT = Path(__file__).resolve().parents[1]
TOUR = [
    ("pay_invoice", "lost_response", "keys", "none"),
    ("pay_invoice", "lost_response", "keys", "oncecall"),
    ("pay_invoice", "lost_response", "neither", "oncecall"),
]


def test_committed_recorded_runs_match_a_fresh_build() -> None:
    committed = json.loads(site.RECORDED.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(site.recorded())), (
        "web/data/recorded.json is stale: run `uv run oncecall site-data`"
    )


def test_every_choice_has_a_recorded_run_with_its_own_id() -> None:
    rec = site.recorded()
    combos = list(itertools.product(SCENARIO_CHOICES, FAULT_CHOICES, OFFERS, PROTECTIONS))
    assert sorted(rec["runs"]) == sorted("|".join(c) for c in combos)
    ids = [r["id"] for r in rec["runs"].values()]
    assert len(set(ids)) == len(ids) and all(i.startswith("rec-") for i in ids)
    assert all(r["recorded"] is True and r["live"] is False for r in rec["runs"].values())
    assert rec["options"]["live"] is False


def test_a_recorded_run_equals_the_live_scripted_run(tmp_path: Path) -> None:
    client = TestClient(create_app(str(tmp_path / "api.db")))
    runs = site.recorded()["runs"]
    for combo in TOUR:
        body = dict(zip(("scenario", "fault", "offers", "protection"), combo, strict=True))
        live = client.post("/api/playground", json=body).json()
        recorded = runs["|".join(combo)]
        drop = {"id", "notice", "recorded"}
        assert {k: v for k, v in live.items() if k not in drop} == {
            k: v for k, v in recorded.items() if k not in drop
        }
    # The tour's story holds in the recording: two payments, then one.
    assert [runs["|".join(c)]["effects"] for c in TOUR[:2]] == [2, 1]


def test_the_space_allows_the_pages_origin() -> None:
    urls = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["urls"]
    owner = re.search(r"github\.com/([^/]+)/", next(iter(urls.values())))
    assert owner, urls
    docker = (ROOT / "docker" / "space.Dockerfile").read_text(encoding="utf-8")
    assert f"ONCECALL_API_ORIGINS=https://{owner.group(1).lower()}.github.io" in docker
    pages = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "NEXT_PUBLIC_BASE_PATH: /${{ github.event.repository.name }}" in pages
    assert "github.event.repository.private == false" in pages
