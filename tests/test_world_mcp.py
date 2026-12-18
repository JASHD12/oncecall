"""T012: the world's services served over MCP (in memory, stdio, Streamable HTTP)."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import anyio
from mcp import Client, StdioServerParameters

from oncecall.world.mcp_server import make_world_server, read_truth
from oncecall.world.services import ServiceMode

INVOICE = {"invoice_id": "inv-1", "amount_cents": 4999, "currency": "EUR"}


async def _pay_twice(target: Any, key: str | None = None) -> list[Any]:
    async with Client(target, read_timeout_seconds=20) as client:
        args = dict(INVOICE, **({"idempotency_key": key} if key else {}))
        a = await client.call_tool("pay_invoice", args)
        b = await client.call_tool("pay_invoice", args)
        return [a, b]


def test_in_memory_no_keys_repeats_the_payment() -> None:
    server, service = make_world_server("payments", ServiceMode.NO_KEYS)
    results = anyio.run(_pay_twice, server)
    assert all(not r.is_error for r in results)
    assert service.truth.count("payments", "pay_invoice", "inv-1") == 2


def test_in_memory_keys_replays_instead_of_paying_again() -> None:
    server, service = make_world_server("payments", ServiceMode.KEYS)
    results = anyio.run(_pay_twice, server, "k-1")
    assert all(not r.is_error for r in results)
    assert service.truth.count("payments", "pay_invoice", "inv-1") == 1


def test_annotations_are_truthful_unless_asked_to_lie() -> None:
    async def hints(claim: bool) -> dict[str, Any]:
        server, _ = make_world_server("payments", ServiceMode.KEYS, claim_idempotent=claim)
        async with Client(server) as client:
            tools = (await client.list_tools()).tools
        return {t.name: t.annotations for t in tools}

    honest = anyio.run(hints, False)
    assert honest["pay_invoice"].idempotent_hint is False
    assert honest["pay_invoice"].read_only_hint is False
    assert honest["lookup"].read_only_hint is True
    assert anyio.run(hints, True)["pay_invoice"].idempotent_hint is True


def test_lookup_only_where_the_mode_offers_it() -> None:
    async def names(mode: ServiceMode) -> set[str]:
        server, _ = make_world_server("payments", mode)
        async with Client(server) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert "lookup" not in anyio.run(names, ServiceMode.NO_KEYS)
    assert "lookup" in anyio.run(names, ServiceMode.LOOKUP_ONLY)


def test_validation_error_is_a_tool_error_and_executes_nothing() -> None:
    async def bad() -> Any:
        server, service = make_world_server("payments", ServiceMode.NO_KEYS)
        async with Client(server) as client:
            r = await client.call_tool("pay_invoice", {"invoice_id": "x"})
        return r, service

    result, service = anyio.run(bad)
    assert result.is_error
    assert service.truth.effects == []


def _serve_cmd(tmp: Path, *extra: str) -> list[str]:
    truth = tmp / "truth.jsonl"
    return [
        sys.executable,
        "-m",
        "oncecall.cli",
        "world",
        "--service",
        "payments",
        "--mode",
        "no_keys",
        "--truth",
        str(truth),
        *extra,
    ]


def test_stdio_transport(tmp_path: Path) -> None:
    cmd = _serve_cmd(tmp_path, "--transport", "stdio")
    params = StdioServerParameters(command=cmd[0], args=cmd[1:])
    results = anyio.run(_pay_twice, params)
    assert all(not r.is_error for r in results)
    assert len(read_truth(tmp_path / "truth.jsonl")) == 2


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_streamable_http_transport(tmp_path: Path) -> None:
    port = _free_port()
    proc = subprocess.Popen(
        _serve_cmd(tmp_path, "--transport", "http", "--port", str(port)),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        results = anyio.run(_pay_twice, f"http://127.0.0.1:{port}/mcp")
        assert all(not r.is_error for r in results)
        assert len(read_truth(tmp_path / "truth.jsonl")) == 2
    finally:
        proc.terminate()
        proc.wait(timeout=10)
