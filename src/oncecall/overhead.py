"""Latency of a tool call through ``oncecall proxy`` against a direct call (T052).

Starts the simulated payments service (keys mode) and the proxy in front of it as
local subprocesses, both on Streamable HTTP, then times sequential ``tools/call``
requests from one client session:

- direct: client to service;
- proxied, new operation: client to proxy to service (claim, write-ahead, send, settle);
- proxied, replay: the same operation again (answered from the store, no send).

Every number comes from this run on this machine; the report says which machine.
"""

from __future__ import annotations

import contextlib
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio
from mcp import Client


def _port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextlib.contextmanager
def _serve(args: list[str], port: int) -> Iterator[str]:
    proc = subprocess.Popen([sys.executable, "-m", "oncecall.cli", *args],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    try:
        end = time.monotonic() + 30
        while True:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            if time.monotonic() > end or proc.poll() is not None:
                raise RuntimeError(f"server did not start: {args[:2]}")
            time.sleep(0.2)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _stats(ms: list[float]) -> dict[str, float]:
    ordered = sorted(ms)
    p99 = ordered[min(len(ordered) - 1, round(0.99 * (len(ordered) - 1)))]
    return {"n": len(ms), "median": statistics.median(ms), "p99": p99, "max": ordered[-1]}


async def _time_calls(url: str, ids: list[str], warmup: int) -> list[float]:
    out: list[float] = []
    async with Client(url, mode="legacy") as client:
        for i, ref in enumerate(ids):
            args = {"invoice_id": ref, "amount_cents": 100, "currency": "EUR"}
            start = time.perf_counter()
            result = await client.call_tool("pay_invoice", args)
            elapsed = (time.perf_counter() - start) * 1000
            if result.is_error:
                raise RuntimeError(f"call failed: {result.content}")
            if i >= warmup:
                out.append(elapsed)
    return out


def measure(calls: int = 300, warmup: int = 20) -> dict[str, Any]:
    """Run the three series and return their statistics (milliseconds)."""
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "proxy.toml"
        cfg.write_text(
            f'mode = "enforce"\nstore = "{tmp}/proxy.db"\n'
            '[tool.pay_invoice]\noffers = "keys"\nbusiness_key = ["invoice_id"]\n'
            'key_argument = "idempotency_key"\n',
            encoding="utf-8",
        )
        sp, pp = _port(), _port()
        world = ["world", "--service", "payments", "--mode", "keys",
                 "--transport", "http", "--port", str(sp)]  # fmt: skip
        with _serve(world, sp) as service:
            proxy = ["proxy", "--config", str(cfg), "--upstream-url", service,
                     "--transport", "http", "--port", str(pp)]  # fmt: skip
            with _serve(proxy, pp) as proxied:
                n = calls + warmup
                direct = anyio.run(_time_calls, service, [f"d-{i}" for i in range(n)], warmup)
                new = anyio.run(_time_calls, proxied, [f"p-{i}" for i in range(n)], warmup)
                replay = anyio.run(_time_calls, proxied, [f"p-{i}" for i in range(n)], warmup)
    return {
        "machine": f"{platform.system()} {platform.machine()}, Python "
        f"{platform.python_version()}, {platform.processor() or 'cpu unknown'}",
        "calls": calls,
        "warmup": warmup,
        "direct": _stats(direct),
        "proxied_new": _stats(new),
        "proxied_replay": _stats(replay),
    }


def report(r: dict[str, Any], date: str) -> str:
    """Markdown for docs/OVERHEAD.md."""
    rows = [("direct to the service", r["direct"]),
            ("through the proxy, new operation", r["proxied_new"]),
            ("through the proxy, replay", r["proxied_replay"])]  # fmt: skip
    lines = [
        "# Proxy overhead",
        "",
        f"Measured {date} by `uv run oncecall overhead` on: {r['machine']}.",
        f"{r['calls']} sequential calls per series after {r['warmup']} warm-up calls, one",
        "client session, Streamable HTTP on localhost, SQLite store on local disk. The",
        "service is the simulated payments service in `keys` mode, which does no real work,",
        "so the overhead is large relative to it; against a real API the service time",
        "dominates. Numbers move between machines and runs; CI uploads its own run.",
        "",
        "| series | median ms | p99 ms | max ms |",
        "|---|---|---|---|",
    ]
    for name, s in rows:
        lines.append(f"| {name} | {s['median']:.2f} | {s['p99']:.2f} | {s['max']:.2f} |")
    d, p = r["direct"]["median"], r["proxied_new"]["median"]
    lines += [
        "",
        f"Added median latency for a new operation: {p - d:.2f} ms "
        "(one extra HTTP hop, a claim, a write-ahead update and a settle in SQLite).",
        "",
    ]
    return "\n".join(lines)
