"""Driver: Claude Agent SDK (bundled Claude Code CLI) with a scripted local model.

The CLI talks to a stand-in for the Messages API that runs in this process on
localhost (``ANTHROPIC_BASE_URL``). Turn 1 asks for one ``pay_invoice`` call; any
later turn ends the run, whatever the tool returned. Requests without that tool
(side requests the CLI may make) get a short text answer. Nonessential traffic,
telemetry, error reporting and updates are switched off, HOME is a throwaway
directory, and the API key is a placeholder that only reaches the local stub. No
request leaves the machine apart from the MCP calls to the local fault proxy.
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import uuid

import anyio
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}
TOOL = "mcp__world__pay_invoice"
STATE: dict = {"turns": 0, "seen": [], "requests": 0}


def _tool_results(messages: list) -> list[str]:
    out = []
    for m in messages:
        content = m.get("content")
        if m.get("role") != "user" or not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                inner = block.get("content")
                if isinstance(inner, list):
                    inner = " ".join(b.get("text", "") for b in inner if isinstance(b, dict))
                out.append(("ERROR: " if block.get("is_error") else "") + str(inner))
    return out


def _reply(body: dict) -> list[dict]:
    """Content blocks of the scripted answer for one request."""
    tools = {t.get("name") for t in body.get("tools", []) if isinstance(t, dict)}
    if TOOL not in tools:
        return [{"type": "text", "text": "ok"}]
    STATE["turns"] += 1
    results = _tool_results(body.get("messages", []))
    if results:
        STATE["seen"] = results
        return [{"type": "text", "text": "done"}]
    return [
        {"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:20], "name": TOOL, "input": ARGS}
    ]


def _sse(body: dict, blocks: list[dict]):
    stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    usage = {"input_tokens": 1, "output_tokens": 1}
    msg = {
        "id": "msg_" + uuid.uuid4().hex[:20],
        "type": "message",
        "role": "assistant",
        "model": body.get("model", "stub"),
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": usage,
    }

    def ev(name: str, data: dict) -> bytes:
        return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()

    yield ev("message_start", {"type": "message_start", "message": msg})
    for i, b in enumerate(blocks):
        if b["type"] == "text":
            yield ev(
                "content_block_start",
                {
                    "type": "content_block_start",
                    "index": i,
                    "content_block": {"type": "text", "text": ""},
                },
            )
            yield ev(
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "text_delta", "text": b["text"]},
                },
            )
        else:
            start = {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}
            yield ev(
                "content_block_start",
                {"type": "content_block_start", "index": i, "content_block": start},
            )
            yield ev(
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"])},
                },
            )
        yield ev("content_block_stop", {"type": "content_block_stop", "index": i})
    yield ev(
        "message_delta",
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
    )
    yield ev("message_stop", {"type": "message_stop"})


async def messages(request: Request) -> Response:
    body = await request.json()
    STATE["requests"] += 1
    blocks = _reply(body)
    if body.get("stream"):
        return StreamingResponse(_sse(body, blocks), media_type="text/event-stream")
    stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    return JSONResponse(
        {
            "id": "msg_stub",
            "type": "message",
            "role": "assistant",
            "model": body.get("model", "stub"),
            "content": blocks,
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )


async def other(request: Request) -> Response:
    if request.url.path.endswith("/count_tokens"):
        return JSONResponse({"input_tokens": 1})
    return JSONResponse(
        {"type": "error", "error": {"type": "not_found_error", "message": "stub"}}, status_code=404
    )


def _serve_stub() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])
    app = Starlette(
        routes=[
            Route("/v1/messages", messages, methods=["POST"]),
            Route("/{path:path}", other, methods=["GET", "POST"]),
        ]
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    end = time.monotonic() + 30
    while not server.started and time.monotonic() < end:
        time.sleep(0.05)
    return port


async def main(url: str, opt: dict) -> dict:
    from claude_agent_sdk import ClaudeAgentOptions, query

    port = _serve_stub()
    home = tempfile.mkdtemp(prefix="cas-home-")
    env = {
        "HOME": home,
        "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{port}",
        "ANTHROPIC_API_KEY": "placeholder-for-local-stub",  # not a real key
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_TELEMETRY": "1",
        "DISABLE_ERROR_REPORTING": "1",
        "DISABLE_AUTOUPDATER": "1",
    }
    if "mcp_tool_timeout_ms" in opt:
        env["MCP_TOOL_TIMEOUT"] = str(opt["mcp_tool_timeout_ms"])
    options = ClaudeAgentOptions(
        tools=[],
        allowed_tools=[TOOL],
        mcp_servers={"world": {"type": "http", "url": url}},
        env=env,
        cwd=home,
        max_turns=4,
        setting_sources=[],
    )
    outcome = "completed"
    async for message in query(prompt="pay invoice inv-1", options=options):
        if type(message).__name__ == "ResultMessage" and getattr(message, "is_error", False):
            outcome = f"result error: {getattr(message, 'subtype', '')}"
    return {
        "outcome": outcome,
        "seen": " | ".join(STATE["seen"])[:200],
        "model_turns": STATE["turns"],
    }


def run() -> None:
    url, opt = sys.argv[1], json.loads(sys.argv[2])
    try:
        res = anyio.run(main, url, opt)
    except BaseException as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        res = {
            "outcome": "raised",
            "seen": f"{type(exc).__name__}: {exc}"[:200],
            "model_turns": STATE["turns"],
        }
    from importlib.metadata import version

    res["mcp_version"] = version("mcp")
    res["sdk_version"] = version("claude-agent-sdk")
    print("RESULT " + json.dumps(res), flush=True)
    os._exit(0)  # the stub's server thread must not keep the process alive


run()
