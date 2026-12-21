"""The web API and the playground (T070)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from oncecall.api.app import NOTICE, Limiter, Store, create_app
from oncecall.api.playground import (
    FAULT_CHOICES,
    OFFERS,
    Choice,
    all_choices,
    choice_of,
    play,
)

AMBIGUOUS = ["lost_response", "timeout_after_commit", "late_commit", "error_after_commit"]


@pytest.mark.parametrize("fault", AMBIGUOUS)
@pytest.mark.parametrize("offers", list(OFFERS))
def test_the_retrying_agent_repeats_without_protection(fault: str, offers: str) -> None:
    out = play(Choice(fault=fault, offers=offers))
    assert out["effects"] == 2 and out["verdict"] == "repeated"


@pytest.mark.parametrize("fault", AMBIGUOUS)
@pytest.mark.parametrize("offers", ["keys", "read_back"])
def test_oncecall_gives_one_effect_when_the_service_offers_a_way(fault: str, offers: str) -> None:
    out = play(Choice(fault=fault, offers=offers, protection="oncecall"))
    assert out["effects"] == 1 and out["agent_saw"] == ["success"]
    assert out["decisions"], "the decisions are part of the trace"


@pytest.mark.parametrize("fault", AMBIGUOUS)
def test_oncecall_holds_when_the_service_offers_neither(fault: str) -> None:
    out = play(Choice(fault=fault, offers="neither", protection="oncecall"))
    assert out["effects"] == 1
    assert out["agent_saw"][0].startswith("Held")


def test_duplicate_delivery_needs_keys_at_the_service() -> None:
    """The network delivers twice: only a service that honours keys can stop that."""
    assert (
        play(Choice(fault="duplicate_delivery", offers="keys", protection="oncecall"))["effects"]
        == 1
    )
    for offers in ("read_back", "neither"):
        out = play(Choice(fault="duplicate_delivery", offers=offers, protection="oncecall"))
        assert out["effects"] == 2


def test_every_menu_combination_runs() -> None:
    for fault in FAULT_CHOICES:
        for scenario in ("pay_invoice", "redeem", "send_email"):
            for protection in ("none", "oncecall"):
                play(Choice(scenario, fault, "keys", protection))
    with pytest.raises(ValueError):
        play(Choice(fault="meteor"))


def _client(tmp_path: Path, **kw: Any) -> TestClient:
    return TestClient(create_app(str(tmp_path / "api.db"), **kw))


def test_results_and_notice(tmp_path: Path) -> None:
    c = _client(tmp_path)
    assert c.get("/api/health").json()["notice"] == NOTICE
    index = c.get("/api/results").json()
    names = {r["name"] for r in index["results"]}
    assert {"audit", "frameworks", "libraries", "overhead"} <= names
    assert "CC BY 4.0" in index["licence"]
    audit = c.get("/api/results/audit").json()
    assert audit["round"] == "round3"
    assert c.get("/api/results/nothing").status_code == 404


def test_playground_run_has_a_permanent_link(tmp_path: Path) -> None:
    c = _client(tmp_path)
    r = c.post("/api/playground", json={"fault": "lost_response", "protection": "oncecall"})
    assert r.status_code == 200
    body = r.json()
    assert body["effects"] == 1 and body["notice"] == NOTICE and body["usd"] == 0.0
    again = c.get(f"/api/traces/{body['id']}").json()
    assert again == body
    # The link names the choice, so it outlives the database, and nothing is stored (T214).
    assert body["id"] == "rec-pay_invoice-lost_response-keys-oncecall"
    fresh = TestClient(create_app(str(tmp_path / "other.db")))
    assert fresh.get(f"/api/traces/{body['id']}").json() == body
    db = sqlite3.connect(tmp_path / "api.db")
    assert db.execute("SELECT count(*) FROM runs").fetchone() == (0,)
    assert c.get("/api/traces/unknown").status_code == 404
    assert c.post("/api/playground", json={"fault": "meteor"}).status_code == 422


def test_rate_limit(tmp_path: Path) -> None:
    now = {"t": 0.0}
    c = _client(tmp_path, play_per_minute=2, clock=lambda: now["t"])
    assert [c.post("/api/playground", json={}).status_code for _ in range(3)] == [200, 200, 429]
    now["t"] = 61.0
    assert c.post("/api/playground", json={}).status_code == 200


def test_live_model_is_off_unless_configured(tmp_path: Path) -> None:
    c = _client(tmp_path)
    assert c.post("/api/playground", json={"live": True}).status_code == 503


def test_live_runs_stop_at_the_daily_cap(tmp_path: Path) -> None:
    """The cost-cap test: live runs stop before the cap; the scripted agent still works."""
    calls = {"n": 0}

    def fake_live(choice: Choice) -> tuple[dict[str, Any], float]:
        calls["n"] += 1
        return play(choice), 0.04

    day = {"d": "2026-12-16"}
    c = _client(
        tmp_path,
        live_runner=fake_live,
        daily_cap_usd=0.10,
        live_cost_ceiling_usd=0.04,
        live_per_minute=100,
        today=lambda: day["d"],
    )
    codes = [c.post("/api/playground", json={"live": True}).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]  # 0.04 + 0.04, then 0.08 + 0.04 > 0.10
    assert calls["n"] == 2
    assert c.post("/api/playground", json={}).status_code == 200
    day["d"] = "2026-12-17"
    assert c.post("/api/playground", json={"live": True}).status_code == 200


def test_cors_allows_only_the_configured_site(tmp_path: Path) -> None:
    app = create_app(str(tmp_path / "c.db"), origins=["https://site.example"])
    c = TestClient(app)
    ok = c.get("/api/health", headers={"Origin": "https://site.example"})
    assert ok.headers.get("access-control-allow-origin") == "https://site.example"
    other = c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_library_names_are_withheld_by_default(tmp_path: Path) -> None:
    rows = TestClient(create_app(str(tmp_path / "l.db"))).get("/api/results/libraries").json()
    shown = {r["adapter"] for r in rows}
    assert all(n.startswith(("library ", "reference")) for n in shown)
    named = TestClient(create_app(str(tmp_path / "m.db"), name_libraries=True))
    assert not all(
        r["adapter"].startswith(("library ", "reference"))
        for r in named.get("/api/results/libraries").json()
    )


def test_one_process_serves_site_and_api(tmp_path: Path) -> None:
    site_dir = tmp_path / "out"
    (site_dir / "playground").mkdir(parents=True)
    (site_dir / "index.html").write_text("<p>home</p>")
    (site_dir / "playground" / "index.html").write_text("<p>playground</p>")
    c = _client(tmp_path, static_dir=site_dir)
    assert c.get("/").text == "<p>home</p>"
    assert c.get("/playground/").text == "<p>playground</p>"
    assert c.get("/api/health").json()["status"] == "ok"  # API routes win over files
    assert c.get("/no-such-page/").status_code == 404


def test_rate_limit_counts_the_visitor_behind_a_proxy(tmp_path: Path) -> None:
    c = _client(tmp_path, play_per_minute=1, client_header="x-forwarded-for")
    first = {"x-forwarded-for": "203.0.113.5, 10.0.0.1"}
    assert c.post("/api/playground", json={}, headers=first).status_code == 200
    assert c.post("/api/playground", json={}, headers=first).status_code == 429
    other = {"x-forwarded-for": "198.51.100.7, 10.0.0.1"}
    assert c.post("/api/playground", json={}, headers=other).status_code == 200
    stored = (tmp_path / "api.db").read_bytes()
    assert b"203.0.113.5" not in stored  # used for the limit only, never stored


def test_stats_count_runs_per_day_and_nothing_else(tmp_path: Path) -> None:
    c = _client(tmp_path, today=lambda: "2026-12-16")
    for _ in range(3):
        c.post("/api/playground", json={}, headers={"x-forwarded-for": "203.0.113.9"})
    s = c.get("/api/stats").json()
    assert s["since"] and len(s["days"]) == 1
    day = s["days"][0]
    assert day["scripted"] == 3 and day["live"] == 0 and day["usd"] == 0.0
    assert set(day) == {"day", "scripted", "live", "usd"}
    assert "203.0.113.9" not in json.dumps(s)


def test_every_run_id_names_its_choice() -> None:
    ids = [c.run_id for c in all_choices()]
    assert len(set(ids)) == len(ids)
    assert all(choice_of(i) == c for i, c in zip(ids, all_choices(), strict=True))
    assert choice_of("rec-nothing") is None


def test_only_the_newest_live_runs_are_kept(tmp_path: Path) -> None:
    store = Store(str(tmp_path / "s.db"), keep_live=3)
    for n in range(5):
        store.save(f"run{n}", "2026-12-21", {"id": f"run{n}"})
    assert [store.get(f"run{n}") is not None for n in range(5)] == [False, False, True, True, True]


def test_the_limiter_forgets_quiet_clients_and_has_a_ceiling() -> None:
    now = {"t": 0.0}
    limit = Limiter(1, lambda: now["t"], max_clients=100)
    for n in range(500):
        assert limit.allow(f"client {n}")
    assert len(limit.seen) == 100
    assert not limit.allow("client 499")
    now["t"] = 61.0
    assert limit.allow("client 499")
    assert list(limit.seen) == ["client 499"]


def test_the_site_is_compressed_and_hashed_files_may_be_kept(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    (out / "_next" / "static").mkdir(parents=True)
    (out / "index.html").write_text("<p>home</p>" * 500)
    (out / "_next" / "static" / "a1b2.js").write_text("let x = 1;\n" * 500)
    c = _client(tmp_path, static_dir=out)
    script = c.get("/_next/static/a1b2.js")
    assert script.headers["content-encoding"] == "gzip"
    assert script.headers["cache-control"] == "public, max-age=31536000, immutable"
    home = c.get("/")
    assert home.headers["content-encoding"] == "gzip"
    assert home.headers["cache-control"] == "no-cache"
    again = c.get("/", headers={"If-None-Match": home.headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"
