"""Many visitors at once against a server on this machine (T214).

    uv run python scripts/load_check.py --url http://127.0.0.1:7860 --visitors 100

Each visitor opens the home page with its scripts and styles, asks for the menus of the
playground and runs three cases, with its own address in the header the Space uses for the
limits. It prints JSON with the count and the latency per kind of request, and exits 1 if
any answer was not 200. It refuses any address that is not this machine: the live demo is
one small shared computer and must not be tested like this.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from urllib.parse import urlsplit

import httpx2 as httpx

LOCAL = {"127.0.0.1", "localhost", "::1"}
CASES = [
    {"fault": "lost_response", "protection": "none"},
    {"fault": "lost_response", "protection": "oncecall"},
    {"fault": "late_commit", "offers": "neither", "protection": "oncecall"},
]


async def visit(url: str, n: int, seen: dict[str, list[tuple[int, float]]]) -> int:
    """One visitor; returns the bytes received."""
    headers = {"x-forwarded-for": f"10.0.{n // 256}.{n % 256}", "accept-encoding": "gzip"}
    received = 0
    async with httpx.AsyncClient(base_url=url, headers=headers, timeout=60) as client:

        async def timed(kind: str, method: str, path: str, **kw: object) -> httpx.Response:
            nonlocal received
            start = time.perf_counter()
            try:
                r = await client.request(method, path, **kw)  # type: ignore[arg-type]
            except httpx.TransportError:  # counted as a failed request, never hidden
                seen[kind].append((0, time.perf_counter() - start))
                return httpx.Response(0)
            seen[kind].append((r.status_code, time.perf_counter() - start))
            received += r.num_bytes_downloaded
            return r

        home = await timed("page", "GET", "/")
        files = sorted(set(re.findall(r'(?:src|href)="(/_next/static/[^"]+)"', home.text)))
        await asyncio.gather(*(timed("static file", "GET", f) for f in files))
        await timed("menus", "GET", "/api/playground/options")
        for case in CASES:
            await timed("run", "POST", "/api/playground", json=case)
    return received


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:7860")
    ap.add_argument("--visitors", type=int, default=100)
    args = ap.parse_args()
    if urlsplit(args.url).hostname not in LOCAL:
        print("refused: only a server on this machine may be tested")
        return 2
    seen: dict[str, list[tuple[int, float]]] = defaultdict(list)
    start = time.perf_counter()
    received = await asyncio.gather(*(visit(args.url, n, seen) for n in range(args.visitors)))
    seconds = time.perf_counter() - start
    report = {
        kind: {
            "requests": len(rows),
            "not_ok": sum(code != 200 for code, _ in rows),
            "median_ms": round(1000 * statistics.median(t for _, t in rows)),
            "worst_ms": round(1000 * max(t for _, t in rows)),
        }
        for kind, rows in seen.items()
    }
    print(
        json.dumps(
            {
                "visitors": args.visitors,
                "seconds": round(seconds, 1),
                "kilobytes_per_visitor": round(sum(received) / len(received) / 1024),
                **report,
            },
            indent=2,
        )
    )
    return int(any(kind["not_ok"] for kind in report.values()))


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
