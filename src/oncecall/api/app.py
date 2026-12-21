"""FastAPI application: stored results, playground runs and their traces.

    uv run --extra web uvicorn --factory oncecall.api.app:app_from_env   # SQLite file

With ``ONCECALL_STATIC_DIR`` set to the built site (``web/out``), the same process also
serves the site, so one container is the whole application (the Hugging Face Space,
docs/OPERATIONS.md).

Read-only results come from the committed result files; nothing is computed here
that the repository's own commands do not compute. Scripted playground runs are
counted per day and made again from their id; only live-model runs are stored. The
optional live model is off unless the deployment provides one; when on, it is
rate-limited per client and stops at a daily spending cap.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import threading
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from oncecall import resources
from oncecall.api.playground import (
    FAULT_CHOICES,
    OFFERS,
    PROTECTIONS,
    SCENARIO_CHOICES,
    Choice,
    choice_of,
    play,
)
from oncecall.api.practice import PRESET_OF, Practice, PracticeError, practice_app
from oncecall.site import LICENCE, anonymize_libraries
from oncecall.world.services import ServiceMode

ROOT = resources.REPO
NOTICE = (
    "Research project. Every service here is simulated; no real payment, order or "
    "message is ever made. Nothing here is advice."
)

#: Result sets the API serves: name -> (file under the repository, what it is).
RESULTS = {
    "audit": ("audit/results/round3.json", "MCP servers under a lost response (docs/AUDIT.md)"),
    "frameworks": ("audit/results/frameworks1.json", "which layer retries (docs/FRAMEWORKS.md)"),
    "libraries": ("audit/results/libraries.json", "protection libraries (docs/LIBRARIES.md)"),
    "overhead": ("audit/results/overhead.json", "latency added by the proxy (docs/OVERHEAD.md)"),
    "proxied": ("audit/results/proxied1.json", "the audit behind the proxy (docs/AUDIT.md)"),
}

#: A live run: takes the choice, returns (trace, cost in USD).
LiveRunner = Callable[[Choice], tuple[dict[str, Any], float]]


class PlayRequest(BaseModel):
    scenario: str = "pay_invoice"
    fault: str = "lost_response"
    offers: str = "keys"
    protection: str = "none"
    live: bool = False


class Limiter:
    """At most ``per_minute`` requests per client in any 60-second window. Clients that
    were quiet for a minute are forgotten, and at most ``max_clients`` are remembered, so
    a stream of new addresses cannot fill the memory (T214)."""

    def __init__(
        self,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        max_clients: int = 10_000,
    ) -> None:
        self.per_minute, self.clock, self.max_clients = per_minute, clock, max_clients
        self.seen: dict[str, deque[float]] = {}
        self.swept = clock()
        self.lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = self.clock()
        with self.lock:
            if now - self.swept >= 60:
                self.seen = {c: q for c, q in self.seen.items() if now - q[-1] < 60}
                self.swept = now
            q = self.seen.pop(client, None) or deque()
            while q and now - q[0] >= 60:
                q.popleft()
            allowed = len(q) < self.per_minute
            if allowed:
                q.append(now)
            if q:
                self.seen[client] = q  # last in the order: the first is quiet for longest
            if len(self.seen) > self.max_clients:
                del self.seen[next(iter(self.seen))]
            return allowed


class Store:
    """Live-model runs, counts per day and daily spending in SQLite (one file). Scripted
    runs are only counted: their choice makes them again (``Choice.run_id``)."""

    def __init__(self, path: str, keep_live: int = 1000) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.keep_live = keep_live
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, "
                "created TEXT, live INTEGER, trace TEXT)"
            )
            self.db.execute("CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, usd REAL)")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS counts (day TEXT, live INTEGER, n INTEGER, "
                "PRIMARY KEY (day, live))"
            )

    def count(self, day: str, live: bool) -> None:
        """Count one run of a UTC day."""
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO counts VALUES (?, ?, 1) "
                "ON CONFLICT(day, live) DO UPDATE SET n = n + 1",
                (day, int(live)),
            )

    def save(self, run_id: str, created: str, trace: dict[str, Any]) -> None:
        """Keep a live-model run; the oldest go when there are more than ``keep_live``."""
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO runs VALUES (?, ?, 1, ?)", (run_id, created, json.dumps(trace))
            )
            self.db.execute(
                "DELETE FROM runs WHERE rowid NOT IN "
                "(SELECT rowid FROM runs ORDER BY rowid DESC LIMIT ?)",
                (self.keep_live,),
            )

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.db.execute("SELECT trace FROM runs WHERE id = ?", (run_id,)).fetchone()
        return None if row is None else dict(json.loads(row[0]))

    def spent(self, day: str) -> float:
        with self.lock:
            row = self.db.execute("SELECT usd FROM spend WHERE day = ?", (day,)).fetchone()
        return 0.0 if row is None else float(row[0])

    def stats(self) -> list[dict[str, Any]]:
        """Runs per UTC day and kind (scripted or live), with the day's spending."""
        with self.lock:
            rows = self.db.execute("SELECT day, live, n FROM counts ORDER BY day").fetchall()
            spend = dict(self.db.execute("SELECT day, usd FROM spend").fetchall())
        days: dict[str, dict[str, Any]] = {}
        for day, live, n in rows:
            d = days.setdefault(day, {"day": day, "scripted": 0, "live": 0, "usd": 0.0})
            d["live" if live else "scripted"] = n
        for day, usd in spend.items():
            days.setdefault(day, {"day": day, "scripted": 0, "live": 0, "usd": 0.0})["usd"] = usd
        return [days[k] for k in sorted(days)]

    def add_spend(self, day: str, usd: float) -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO spend VALUES (?, ?) ON CONFLICT(day) DO UPDATE "
                "SET usd = usd + excluded.usd",
                (day, usd),
            )


class Site(StaticFiles):
    """The built site. Files under ``_next/static`` carry a hash in their name, so a
    browser may keep them; everything else is asked for again (T214)."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        path = str(args[0] if args else kwargs["full_path"]).replace("\\", "/")
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if "/_next/static/" in path else "no-cache"
        )
        return response


def create_app(
    db_path: str = "oncecall-api.db",
    *,
    live_runner: LiveRunner | None = None,
    daily_cap_usd: float = 1.0,
    live_cost_ceiling_usd: float = 0.05,
    play_per_minute: int = 30,
    live_per_minute: int = 3,
    today: Callable[[], str] = lambda: dt.datetime.now(dt.UTC).date().isoformat(),
    clock: Callable[[], float] = time.monotonic,
    results_root: Path = ROOT,
    origins: Sequence[str] = (),
    name_libraries: bool = False,
    static_dir: Path | None = None,
    client_header: str | None = None,
    practice: Practice | None = None,
    live_model: str | None = None,
    practice_per_minute: int = 120,
    practice_new_per_minute: int = 5,
) -> FastAPI:
    """Build the app. ``live_cost_ceiling_usd`` is the most one live run may cost: a
    live run starts only if today's spending plus that ceiling stays within the cap.

    ``static_dir`` serves the built site at ``/`` after every API route. Behind a
    proxy, ``client_header`` names the header with the visitor's address (the first
    entry counts); it is used only for the per-minute limits, in memory, never stored.

    ``practice`` holds the practice servers (``oncecall.api.practice``); they run
    inside the app's lifespan."""
    store = Store(db_path)
    play_limit = Limiter(play_per_minute, clock)
    live_limit = Limiter(live_per_minute, clock)
    practice = practice if practice is not None else Practice(clock)
    practice_limit = Limiter(practice_per_minute, clock)
    practice_new_limit = Limiter(practice_new_per_minute, clock)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with practice.lifespan():
            yield

    app = FastAPI(title="oncecall", description=NOTICE, lifespan=lifespan)
    # Scripts and result files shrink to about a quarter; event streams are left alone.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    if origins:
        # The static site calls the playground from another origin; only GET and POST.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "notice": NOTICE, "live_model": live_runner is not None}

    started = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        """Counts only: no addresses, no choices, no traces."""
        return {"since": started, "days": store.stats(), "notice": NOTICE}

    @app.get("/api/results")
    def results_index() -> dict[str, Any]:
        sets = []
        for name, (rel, what) in RESULTS.items():
            path = results_root / rel
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                sets.append(
                    {
                        "name": name,
                        "what": what,
                        "source": rel,
                        "date": data.get("date") if isinstance(data, dict) else None,
                    }
                )
        return {"notice": NOTICE, "licence": LICENCE, "results": sets}

    @app.get("/api/results/{name}")
    def result(name: str) -> Any:
        if name not in RESULTS:
            raise HTTPException(404, f"no result set named {name!r}")
        path = results_root / RESULTS[name][0]
        if not path.exists():
            raise HTTPException(404, f"{RESULTS[name][0]} is not there")
        data = json.loads(path.read_text(encoding="utf-8"))
        if name == "libraries" and not name_libraries:
            # Names stay private until the maintainers have had 14 days (H12).
            data = anonymize_libraries(data)
        return data

    @app.get("/api/playground/options")
    def options() -> dict[str, Any]:
        return {
            "scenario": list(SCENARIO_CHOICES),
            "fault": list(FAULT_CHOICES),
            "offers": list(OFFERS),
            "protection": list(PROTECTIONS),
            "live": live_runner is not None,
            "live_model": live_model if live_runner is not None else None,
            "live_runs_left": (
                max(0, int((daily_cap_usd - store.spent(today())) // live_cost_ceiling_usd))
                if live_runner is not None
                else 0
            ),
            "notice": NOTICE,
        }

    def client_of(request: Request) -> str:
        if client_header and (value := request.headers.get(client_header)):
            return value.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    @app.post("/api/playground")
    def playground(req: PlayRequest, request: Request) -> dict[str, Any]:
        client = client_of(request)
        choice = Choice(req.scenario, req.fault, req.offers, req.protection)
        try:
            choice.validate()
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not play_limit.allow(client):
            raise HTTPException(429, "too many runs; try again in a minute")
        if req.live:
            if live_runner is None:
                raise HTTPException(503, "the live model is off on this deployment")
            if not live_limit.allow(client):
                raise HTTPException(429, "too many live runs; try again in a minute")
            day = today()
            if store.spent(day) + live_cost_ceiling_usd > daily_cap_usd:
                raise HTTPException(
                    429,
                    "today's spending cap for live runs is reached; the scripted agent still works",
                )
            trace, usd = live_runner(choice)
            store.add_spend(day, usd)
            run_id = uuid.uuid4().hex[:12]
            trace = {"id": run_id, "notice": NOTICE, **trace, "live": True, "usd": usd}
            store.save(run_id, day, trace)
            store.count(day, live=True)
            return trace
        store.count(today(), live=False)
        return scripted(choice)

    def scripted(choice: Choice) -> dict[str, Any]:
        run = {"id": choice.run_id, "notice": NOTICE, **play(choice)}
        return {**run, "live": False, "usd": 0.0}

    @app.get("/api/traces/{run_id}")
    def trace(run_id: str) -> dict[str, Any]:
        if (choice := choice_of(run_id)) is not None:
            return scripted(choice)
        found = store.get(run_id)
        if found is None:
            raise HTTPException(404, "no such run")
        return found

    @app.post("/api/practice")
    async def new_practice(request: Request) -> dict[str, Any]:
        """A new practice sandbox: its own simulated worlds for 30 minutes."""
        if not practice_new_limit.allow(client_of(request)):
            raise HTTPException(429, "too many new sandboxes; try again in a minute")
        try:
            sid = await practice.create()
        except PracticeError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        return {
            "sandbox": sid,
            "path": f"/practice/{sid}/{{service}}/{{mode}}/mcp",
            "services": PRESET_OF,
            "modes": [m.value for m in ServiceMode],
            "limits": {
                "idle_minutes": practice.idle_seconds / 60,
                "requests": practice.max_calls,
            },
            "notice": NOTICE,
        }

    def practice_allowed(scope: Any) -> bool:
        return practice_limit.allow(client_of(Request(scope)))

    app.mount("/practice", practice_app(practice, practice_allowed), name="practice")

    if static_dir is not None:
        # Last, so that every /api route above wins.
        app.mount("/", Site(directory=static_dir, html=True), name="site")
    return app


def app_from_env() -> FastAPI:
    """Factory for uvicorn (``--factory``). Settings from the environment:
    ONCECALL_API_DB (SQLite path), ONCECALL_API_ORIGINS (comma list of site origins for
    CORS), ONCECALL_STATIC_DIR (built site to serve), ONCECALL_CLIENT_HEADER (header
    with the visitor's address behind a proxy), ONCECALL_NAME_LIBRARIES; and for the
    live model (off without a token, ``oncecall.api.live``): ONCECALL_HF_TOKEN,
    ONCECALL_LIVE_MODEL, ONCECALL_LIVE_DAILY_CAP_USD (default 0.03) and
    ONCECALL_LIVE_RUN_CEILING_USD (default 0.002)."""
    from oncecall.api.live import DEFAULT_MODEL, runner_from_env

    raw = os.environ.get("ONCECALL_API_ORIGINS", "")
    static = os.environ.get("ONCECALL_STATIC_DIR")
    db = os.environ.get("ONCECALL_API_DB", "oncecall-api.db")
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    return create_app(
        db,
        origins=[o.strip() for o in raw.split(",") if o.strip()],
        name_libraries=os.environ.get("ONCECALL_NAME_LIBRARIES") == "1",
        static_dir=Path(static) if static else None,
        client_header=os.environ.get("ONCECALL_CLIENT_HEADER") or None,
        live_runner=runner_from_env(),
        live_model=os.environ.get("ONCECALL_LIVE_MODEL", DEFAULT_MODEL),
        daily_cap_usd=float(os.environ.get("ONCECALL_LIVE_DAILY_CAP_USD", "0.03")),
        live_cost_ceiling_usd=float(os.environ.get("ONCECALL_LIVE_RUN_CEILING_USD", "0.002")),
    )
