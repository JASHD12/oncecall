#!/usr/bin/env bash
# Browser journeys without Docker: build the site, serve it and the API locally, run
# Playwright. With E2E_NO_SERVERS=1 it only runs the tests (e.g. against compose or a
# running container). With E2E_SINGLE=1 one process serves both, as in the Space image
# (docker/space.Dockerfile): the site calls the API on its own origin. With E2E_LIVE=1
# the API's live model is the scripted stub (scripts/live_stub.py; no network, no cost).
# With E2E_OFFLINE=1 only the static export runs, under /oncecall/ as on GitHub Pages,
# and the API address accepts connections without ever answering (T185).
# E2E_SHARD=1/2 runs the first half of the tests, 2/2 the second (space-e2e.yml).
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"
trap 'for p in $(jobs -p); do pkill -P "$p"; kill "$p"; done 2>/dev/null || true; rm -rf "$T"' EXIT
if [ "${E2E_LIVE:-0}" = 1 ]; then
  uv run python scripts/live_stub.py "$T/stub.port" > "$T/stub.log" 2>&1 &
  for _ in $(seq 30); do [ -s "$T/stub.port" ] && break; sleep 1; done
  export ONCECALL_HF_TOKEN=dummy-not-a-secret
  export ONCECALL_LIVE_BASE_URL="http://127.0.0.1:$(cat "$T/stub.port")/v1"
fi
if [ "${E2E_OFFLINE:-0}" = 1 ]; then
  (cd web && NEXT_PUBLIC_API_URL=http://127.0.0.1:8009 NEXT_PUBLIC_BASE_PATH=/oncecall npm run build > "$T/build.log")
  mkdir "$T/pages" && cp -r web/out "$T/pages/oncecall"
  python3 -c 'import socket,time
s = socket.create_server(("127.0.0.1", 8009))
held = []
while True:
    held.append(s.accept()[0])' > "$T/silent.log" 2>&1 &
  python3 -m http.server 3000 --directory "$T/pages" > "$T/web.log" 2>&1 &
  for _ in $(seq 30); do curl -sf http://localhost:3000/oncecall/ > /dev/null && break; sleep 1; done
  export E2E_SITE_URL=http://localhost:3000/oncecall/
  cd web && npx playwright test e2e/offline.spec.ts e2e/layout.spec.ts e2e/a11y.spec.ts e2e/decide.spec.ts
  exit
elif [ "${E2E_NO_SERVERS:-0}" != 1 ] && [ "${E2E_SINGLE:-0}" = 1 ]; then
  (cd web && NEXT_PUBLIC_API_URL="" npm run build > "$T/build.log")
  ONCECALL_API_DB="$T/api.db" ONCECALL_STATIC_DIR=web/out ONCECALL_CLIENT_HEADER=x-forwarded-for \
    uv run uvicorn --factory oncecall.api.app:app_from_env --port 7860 > "$T/api.log" 2>&1 &
  for _ in $(seq 30); do curl -sf http://localhost:7860/api/health > /dev/null && break; sleep 1; done
  export E2E_SITE_URL=http://localhost:7860 E2E_API_URL=http://localhost:7860
elif [ "${E2E_NO_SERVERS:-0}" != 1 ]; then
  (cd web && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run build > "$T/build.log")
  ONCECALL_API_DB="$T/api.db" ONCECALL_API_ORIGINS=http://localhost:3000 \
    uv run uvicorn --factory oncecall.api.app:app_from_env --port 8000 > "$T/api.log" 2>&1 &
  python3 -m http.server 3000 --directory web/out > "$T/web.log" 2>&1 &
  for _ in $(seq 30); do curl -sf http://localhost:8000/api/health > /dev/null && break; sleep 1; done
fi
cd web && npx playwright test ${E2E_GREP:+--grep "$E2E_GREP"} ${E2E_SHARD:+--shard="$E2E_SHARD"}
