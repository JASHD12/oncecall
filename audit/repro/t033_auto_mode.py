"""T033: does the official Python SDK client in `auto` mode connect over stdio to the
official reference servers? Each server is started the same way for both modes.

Run: uv run --isolated --no-project --exclude-newer 2026-12-16 --with mcp==2.3.0 \
       python audit/repro/t033_auto_mode.py
Needs Node (npx), git and uv (uvx). Each server gets a fresh temporary directory;
nothing else is touched.
"""

import json
import os
import tempfile

import anyio
from mcp import Client, StdioServerParameters

SERVERS = {
    "filesystem": ["npx", "-y", "@modelcontextprotocol/server-filesystem@2.4.3", "{dir}"],
    "memory": ["npx", "-y", "@modelcontextprotocol/server-memory@2.2.3"],
    "git": [
        "sh",
        "-c",
        "git init -q {dir}/repo && exec uvx mcp-server-git==2026.12.11 --repository {dir}/repo",
    ],
}


async def attempt(args: list[str], mode: str) -> str:
    with tempfile.TemporaryDirectory() as d:
        params = StdioServerParameters(
            command=args[0],
            args=[a.format(dir=d) for a in args[1:]],
            # The caller's environment (proxy and certificate settings included), with a
            # throwaway HOME and memory file.
            env={**os.environ, "HOME": d, "MEMORY_FILE_PATH": f"{d}/m.jsonl"},
        )
        try:
            with anyio.fail_after(120):
                async with Client(params, mode=mode) as client:
                    tools = await client.list_tools()
            return f"ok ({len(tools.tools)} tools)"
        except BaseException as exc:  # the outcome is what we report
            while isinstance(exc, BaseExceptionGroup):
                exc = exc.exceptions[0]
            return f"failed: {type(exc).__name__}: {str(exc)[:160]}"


async def main() -> None:
    from importlib.metadata import version

    out = {"mcp": version("mcp"), "results": {}}
    for name, args in SERVERS.items():
        for mode in ("auto", "legacy"):
            out["results"][f"{name}/{mode}"] = await attempt(args, mode)
    print(json.dumps(out, indent=1))


anyio.run(main)
