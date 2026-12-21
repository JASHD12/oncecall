# Operations

How the web application (static site and API) is run, watched, costed and restored.
Each command below was run once locally on 2026-12-16 (T073); the results are noted.
Deployment itself waits for the owner's hosting account (H7), so the hosted steps
are written but not yet run against a real deployment.

## What runs

| Part | What | Where it keeps state |
|---|---|---|
| Site | static files from `web/out` (`npm run build` in `web/`) | none |
| API | `uvicorn --factory oncecall.api.app:app_from_env` | one SQLite file, `ONCECALL_API_DB` |

API settings, all through the environment:

| Variable | Meaning | Default |
|---|---|---|
| `ONCECALL_API_DB` | path of the SQLite file (traces, daily spending) | `oncecall-api.db` |
| `ONCECALL_API_ORIGINS` | comma list of site origins allowed by CORS | none (no browser calls from other origins) |
| `ONCECALL_NAME_LIBRARIES` | `1` shows library names; only after the 14-day wait (H12) | off |

Locally, `docker compose up --build` starts both (site on port 3000, API on port 8000);
without Docker, `make web-e2e` builds the site, starts both and runs the browser tests.

## Health check

```bash
uv run oncecall ops probe --url http://localhost:8000 --calls 20
```

It calls `/api/health` the given number of times and prints JSON with how many answered
`ok`, the median and worst latency, and the first errors. It exits 1 unless every call
was ok; a failed call never counts towards latency.

Run locally: 20 of 20 ok, median 0.98 ms, worst 17.14 ms (the API on the same machine).
With the API stopped: 0 of 2 ok, `Connection refused`, exit code 1.

## Uptime and latency workflow

`.github/workflows/uptime.yml` runs the same probe every six hours (and on demand). It is
skipped until the owner sets the repository variable `ONCECALL_API_URL` after
deployment. A failed probe fails the run, so GitHub notifies the owner; the probe JSON
is kept as an artifact. Every six hours keeps the Actions minutes of a private
repository low.

## Cost per live run

The playground's scripted agent costs nothing: it calls no model. A live-model mode
exists in the API but is off: no deployment provides a model, and `/api/playground`
with `live: true` answers 503 (tested in `tests/test_api.py` and the browser tests).

If the owner turns it on later, two limits apply before any call:

- `live_cost_ceiling_usd` (default 0.05 USD): the most one live run may cost;
- `daily_cap_usd` (default 1.00 USD): a live run starts only if today's spending plus
  the ceiling stays within the cap; otherwise the API answers 429 and the scripted
  agent still works. Spending is stored per UTC day in the `spend` table.

The real cost of a run is the model's input and output tokens times the prices recorded
in `docs/SOURCES.md`; the live runner reports it, and the API adds it to the day's total.
No live run has been made.

## Runbook

| Symptom | Check | Fix |
|---|---|---|
| uptime run failed | `oncecall ops probe` against the URL; the host's logs | restart the API; if the database is damaged, restore (below) |
| playground answers 429 | too many runs from one client in a minute (30 scripted, 3 live) | wait a minute; the limits are in `create_app` |
| live runs answer 429 | the daily cap is reached | nothing; it resets at 00:00 UTC |
| browser shows "The playground API is not reachable" | the site's `NEXT_PUBLIC_API_URL` and the API's `ONCECALL_API_ORIGINS` | rebuild the site with the right URL, or add the site's origin |
| a library name is visible | `ONCECALL_NAME_LIBRARIES` and `web/data/site.json` (`libraries.named`) | unset it and rebuild with `oncecall site-data` before H12 + 14 days |

## Hugging Face Space (since 2026-12-16, docs/DECISIONS.md)

The demo runs as one container on a Hugging Face Docker Space (free "CPU basic"
hardware): `docker/space.Dockerfile` builds the site and serves it from the API process
on port 7860, as user 1000. `scripts/space_bundle.py` builds what is uploaded, and
`.github/workflows/deploy-space.yml` uploads it after CI passes on the public `main`
(variables and secret from H17). Live since 2026-12-18: Space `Jash700/oncecall`,
address `https://jash700-oncecall.hf.space`.

After each deploy, `.github/workflows/space-e2e.yml` waits for the Space to answer and
runs the browser journeys twice: on the Space alone (site and API on one address) and on
GitHub Pages calling the Space (T116). The journeys' paths are relative to
`E2E_SITE_URL`, so the same file runs locally, on the Space and under `/oncecall/`.

The dataset (T131): `.github/workflows/publish-dataset.yml`, started by hand, builds it
with `oncecall dataset build`, uploads it to `ONCECALL_DATASET_ID` with `HF_TOKEN`
(files no longer built are removed) and then runs `scripts/dataset_check.py` against the
uploaded files (T133). Start it again whenever the committed results change.

| Setting (environment) | Value in the image |
|---|---|
| `ONCECALL_STATIC_DIR` | `/app/site` (the built site) |
| `ONCECALL_API_DB` | `/tmp/oncecall/api.db` (not persistent) |
| `ONCECALL_CLIENT_HEADER` | `x-forwarded-for` (visitor address for the per-minute limits only) |
| `ONCECALL_API_ORIGINS` | `https://jashd12.github.io` (the same site on GitHub Pages, below) |

Practice servers (`oncecall.api.practice`, T122): `POST /api/practice` makes a sandbox;
`/practice/{sandbox}/{service}/{mode}/mcp` serves one simulated world per service and
mode. In memory only: a sandbox ends after 30 minutes without a request, at most 200
exist at once (then 429), each takes at most 500 requests, and each client may make 5
sandboxes and 120 practice requests a minute. A restart ends every sandbox.

Live model (`oncecall.api.live`, T141): off unless the Space secret `ONCECALL_HF_TOKEN`
is set (H18). Optional variables: `ONCECALL_LIVE_MODEL` (default
`meta-llama/Llama-3.1-8B-Instruct:groq`), `ONCECALL_LIVE_PRICES` ("input,output" USD per
million tokens; set it with the model), `ONCECALL_LIVE_DAILY_CAP_USD` (default 0.03) and
`ONCECALL_LIVE_RUN_CEILING_USD` (default 0.002). The daily counter is in the database,
which a restart empties, so the provider's own limit (H18) is the backstop. To turn
live mode off, delete the secret and restart the Space.

What a restart loses: stored runs (trace links), `/api/stats`, the day's live spending
counter. What it keeps: everything on the results pages (committed files). The Space
sleeps after 48 hours without visits; the uptime probe every six hours keeps it awake.
A restart was rehearsed locally (docs/exercises/2026-12-16-restart.md).

`/api/stats` returns runs per UTC day, scripted and live, and the day's spending since
the last start. It holds no addresses and no choices. The uptime workflow stores it with
each probe, so the counts survive in the workflow artifacts even when the Space restarts.

Run locally exactly as on the Space, without Docker:

```bash
E2E_SINGLE=1 make web-e2e      # builds the site, serves both from one process on :7860
```

## GitHub Pages (T185)

The same static export is also published to GitHub Pages of the public repository by
`.github/workflows/pages.yml`, after CI passes on `main`, so the first page does not
depend on the Space. It is built under the path `/<repository>/` and calls the API at
the repository variable `ONCECALL_API_URL`. It runs only in the public repository, once
Pages is on with source "GitHub Actions" (H27) and the variable is set.

While the API does not answer within 4 seconds (a sleeping Space takes longer to start),
the tour and the playground say "the live demo is waking" and play recorded runs:
`web/data/recorded.json`, every scripted run (108 choices, seed 1), built by
`oncecall site-data` with the function the API runs and labelled "recorded". The page
asks again every 10 seconds and switches to live runs when the API answers. Practice
sandboxes and the live model need the API and stay hidden until then. Trace links of
recorded runs (`rec-...`) are served from the site. Check it locally:

```bash
E2E_OFFLINE=1 make web-e2e     # the export under /oncecall/, an API that never answers
```

## Cloudflare Pages

[oncecall.pages.dev](https://oncecall.pages.dev/) is the live Cloudflare Pages demo.
`.github/workflows/cloudflare-pages.yml` publishes its root export. The workflow
defaults to the `oncecall` Direct Upload project. Set `CLOUDFLARE_PAGES_PROJECT` if
using the verified `oncecall-playground` fallback. Its production branch must be
`main`. Keep `ONCECALL_API_URL`
set to the Space's HTTPS origin without a trailing slash. Set the repository secrets
`CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` with Pages edit access for that account.
When the Space uses a custom CORS allowlist, include the exact Pages origin alongside
`https://jashd12.github.io` in `ONCECALL_API_ORIGINS`.

The workflow requires successful push CI for the current public `main` commit.
Missing settings skip publication. It builds with an empty `NEXT_PUBLIC_BASE_PATH`
and sets `NEXT_PUBLIC_SITE_URL` to the project origin for link previews. Chromium
checks all nine routes and the recorded demo with API calls blocked. It uploads
the contents of `web/out` and compares the published homepage and trace page
with the tested files. The GitHub Pages export uses a different asset path.
If checks fail after a Pages update, select the last verified production deployment
in Cloudflare and roll back. The GitHub Pages demo remains available during recovery.

## Private files pushed to the public repository (T187)

The job `private-tree-guard` fails and opens an issue when a push to the public
repository carries a file of the private tree. Response, for the owner: make the public
repository private at once; treat the files as disclosed and, if the reports of H12 are
not sent yet, send them the same day; delete the repository and create it again from the
export; point every clone of the private tree at `oncecall-dev`. The steps in full:
`docs/PUBLIC_COPY.md`, "If the private tree reached the public repository".

## Traffic record (T188)

`.github/workflows/traffic.yml` runs in the private repository every Monday (and by
hand). It calls GitHub's four traffic endpoints for the public repository (views and
clones per day, top referrers and paths; all for the last 14 days, counts only) with
the secret `ONCECALL_TRAFFIC_TOKEN` (H28), merges them with `scripts/traffic.py` into
`traffic.json` and commits that to the branch `traffic`. Per day the newest fetch
wins; days GitHub no longer returns are kept. Without the secret it records nothing.
The export leaves the workflow out of the public copy. To read the record:
`git show origin/traffic:traffic.json`. A missed week loses nothing as long as the
next run comes within 14 days.

## Backup and restore

```bash
uv run oncecall ops backup --db "$ONCECALL_API_DB" --out backups/api-$(date -u +%F).db
```

Uses SQLite's online backup, so the API can keep running. It prints the row counts of
the copy.

To restore, stop the API first, then:

```bash
uv run oncecall ops restore --backup backups/api-2026-12-16.db --db "$ONCECALL_API_DB"
```

The backup must pass `PRAGMA integrity_check` before anything is overwritten.

Run locally: started the API, made one playground run (trace `7c828d39e55a`, two
effects), backed up (`{"runs": 1, "spend": 0}`), stopped the API, deleted the database,
restored, restarted: the trace came back with two effects.

The stored results the site shows are in git, so they need no backup; the database holds
only playground traces and the spending totals.
