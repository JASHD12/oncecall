"""Driver: the MCP Python SDK 1.x client (ClientSession over Streamable HTTP) calls once.

This is the client that langchain-mcp-adapters 0.3.2 resolves to. It isolates whether
the hang seen under LangGraph after a dropped response stream comes from the client.
"""

import json
import sys
from datetime import timedelta

import anyio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}


async def main(url: str, opt: dict) -> dict:
    http_kwargs = {}
    session_kwargs = {}
    if "transport_timeout" in opt:  # what langchain-mcp-adapters passes as timeouts
        http_kwargs["timeout"] = opt["transport_timeout"]
        http_kwargs["sse_read_timeout"] = opt["transport_timeout"]
    if "session_timeout" in opt:  # ClientSession's own per-request time-out
        session_kwargs["read_timeout_seconds"] = timedelta(seconds=opt["session_timeout"])
    async with (
        streamablehttp_client(url, **http_kwargs) as (read, write, _sid),
        ClientSession(read, write, **session_kwargs) as session,
    ):
        await session.initialize()
        result = await session.call_tool("pay_invoice", ARGS)
    text = " ".join(getattr(c, "text", "") for c in result.content)
    return {"outcome": "tool_error" if result.isError else "success", "seen": text[:200]}


def run() -> None:
    url, opt = sys.argv[1], json.loads(sys.argv[2])
    try:
        res = anyio.run(main, url, opt)
    except BaseException as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        res = {"outcome": "raised", "seen": f"{type(exc).__name__}: {exc}"[:200]}
    from importlib.metadata import version

    res["mcp_version"] = version("mcp")
    print("RESULT " + json.dumps(res))


run()
