"""Record the public repository's traffic before GitHub drops it (T188, owner item H28).

GitHub keeps views, clones, referrers and popular paths for 14 days only. The weekly
workflow `.github/workflows/traffic.yml` (private repository only) runs this with a
fine-grained token that has "Administration: read" on the public repository (the
workflow's own token cannot read traffic) and commits the merged file to the branch
`traffic`. Without the token it does nothing.

Per day, the newest fetch wins (GitHub's counts for recent days can still change);
days no longer returned are kept. Referrers and paths are a 14-day window, stored as
one snapshot per fetch date. Nothing identifies a visitor: GitHub returns counts only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

API = "https://api.github.com"
ENDPOINTS = {
    "views": "traffic/views",
    "clones": "traffic/clones",
    "referrers": "traffic/popular/referrers",
    "paths": "traffic/popular/paths",
}


def fetch(repo: str, token: str) -> dict[str, Any]:
    """The four traffic endpoints of ``repo`` (owner/name), daily breakdown."""
    out: dict[str, Any] = {}
    for key, path in ENDPOINTS.items():
        req = urllib.request.Request(
            f"{API}/repos/{repo}/{path}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "oncecall-traffic",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            out[key] = json.load(resp)
    return out


def merge(store: dict[str, Any], fetched: dict[str, Any], repo: str, today: str) -> dict[str, Any]:
    """``store`` with one fetch merged in; ``today`` is the fetch date (YYYY-MM-DD)."""
    days: dict[str, dict[str, int]] = dict(store.get("days", {}))
    for kind, counts in (("views", "views"), ("clones", "clones")):
        for row in fetched[kind].get(counts, []):
            day = row["timestamp"][:10]
            entry = dict(days.get(day, {}))
            entry[kind] = row["count"]
            entry[f"{kind}_unique"] = row["uniques"]
            days[day] = entry
    snapshots = [s for s in store.get("snapshots", []) if s["fetched"] != today]
    snapshots.append(
        {"fetched": today, "referrers": fetched["referrers"], "paths": fetched["paths"]}
    )
    return {
        "repo": repo,
        "note": "GitHub traffic counts, merged weekly by scripts/traffic.py; no visitor data",
        "days": dict(sorted(days.items())),
        "snapshots": sorted(snapshots, key=lambda s: s["fetched"]),
    }


def main(argv: list[str] | None = None) -> int:
    """Fetch and merge into ``--store``; without a token, say so and change nothing."""
    import datetime as dt

    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--repo", required=True, help="owner/name of the public repository")
    p.add_argument("--store", type=Path, required=True, help="JSON file to merge into")
    p.add_argument("--fetched", type=Path, help="use this saved fetch instead of the API")
    p.add_argument("--date", help="fetch date to record (default: today, UTC)")
    a = p.parse_args(argv)
    if a.fetched:
        fetched = json.loads(a.fetched.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("ONCECALL_TRAFFIC_TOKEN", "")
        if not token:
            print("traffic: no ONCECALL_TRAFFIC_TOKEN (owner item H28); nothing recorded")
            return 0
        fetched = fetch(a.repo, token)
    today = a.date or dt.datetime.now(dt.UTC).date().isoformat()
    store = json.loads(a.store.read_text(encoding="utf-8")) if a.store.exists() else {}
    merged = merge(store, fetched, a.repo, today)
    a.store.parent.mkdir(parents=True, exist_ok=True)
    a.store.write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"traffic: {len(merged['days'])} days, {len(merged['snapshots'])} snapshots")
    return 0


if __name__ == "__main__":
    sys.exit(main())
