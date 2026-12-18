"""Driver: the official MCP Python SDK client calls the tool once."""

import json
import sys

import anyio
from mcp import Client

ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}


async def main(url: str, opt: dict) -> dict:
    kwargs = {}
    if "read_timeout_seconds" in opt:
        kwargs["read_timeout_seconds"] = opt["read_timeout_seconds"]
    async with Client(url, **kwargs) as client:
        result = await client.call_tool("pay_invoice", ARGS)
    text = " ".join(getattr(c, "text", "") for c in result.content)
    return {"outcome": "tool_error" if result.is_error else "success", "seen": text[:200]}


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
