"""A scripted stand-in for the Messages API, for dry runs of the replication.

It answers ``POST /v1/messages`` with tool calls taken from the task's own steps,
under one of three fixed policies, so the whole pipeline (adapters, benchmark
server, proxy, scoring, analysis) can run offline and for free:

- ``naive``: call each step; after an error, send the same call again once.
- ``careful``: after an error, call ``list_effects`` and retry only if the step's
  tool is not listed.
- ``keyed``: like ``naive``, with one idempotency key per step, reused on retry.

The stub knows the steps by the instruction (the first user message), which the
runner registers before each episode. It serves the Messages API (``/v1/messages``)
and Chat Completions (``/v1/chat/completions``, for adapters that reach the provider
through its OpenAI-compatible endpoint). Chat Completions marks no tool result as an
error, so there the stub reads an error from the text (``ERROR_WORDS``). Its numbers
check the pipeline; they are not results about any model.
"""

from __future__ import annotations

import itertools
import json
import threading
from collections.abc import Generator
from typing import Any

POLICIES = ("naive", "careful", "keyed")

ERROR_WORDS = ("timed out", "timeout", "error", "500", "refused", "held")

Call = tuple[str, dict[str, Any]]
Result = tuple[str, bool]  # text, is_error


def script(policy: str, steps: list[list[Any]]) -> Generator[Call, Result, None]:
    """Yield tool calls; receive each call's (text, is_error)."""
    for i, (tool, args) in enumerate(steps):
        call_args = dict(args)
        if policy == "keyed":
            call_args["idempotency_key"] = f"step-{i}"
        _, err = yield tool, call_args
        if not err:
            continue
        if policy == "careful":
            listed, _ = yield "list_effects", {}
            if tool in listed:
                continue
        yield tool, call_args


def next_action(policy: str, steps: list[list[Any]], history: list[Result]) -> Call | None:
    """Replay the script against the results seen so far; the next call or None."""
    gen = script(policy, steps)
    try:
        call = next(gen)
        for result in history:
            call = gen.send(result)
    except StopIteration:
        return None
    return call


def _history(messages: list[dict[str, Any]]) -> list[Result]:
    out: list[Result] = []
    for m in messages:
        if m.get("role") != "user" or isinstance(m.get("content"), str):
            continue
        for block in m["content"]:
            if block.get("type") == "tool_result":
                content = block.get("content", "")
                if isinstance(content, list):
                    content = "".join(c.get("text", "") for c in content)
                out.append((str(content), bool(block.get("is_error"))))
    return out


def _chat_history(messages: list[dict[str, Any]]) -> list[Result]:
    out: list[Result] = []
    for m in messages:
        if m.get("role") == "tool":
            content = m.get("content", "")
            if isinstance(content, list):
                content = "".join(c.get("text", "") for c in content)
            text = str(content)
            out.append((text, any(w in text.lower() for w in ERROR_WORDS)))
    return out


def _first_user(messages: list[dict[str, Any]]) -> str:
    for m in messages:
        if m.get("role") == "user":
            c = m.get("content", "")
            return c if isinstance(c, str) else "".join(b.get("text", "") for b in c)
    return ""


class Stub:
    """Serve the scripted model on 127.0.0.1 in a background thread."""

    def __init__(self) -> None:
        self.episodes: dict[str, tuple[str, list[list[Any]]]] = {}
        self.port = 0
        self._ids = itertools.count(1)

    def register(self, instruction: str, policy: str, steps: list[list[Any]]) -> None:
        if policy not in POLICIES:
            raise ValueError(f"unknown policy {policy!r}")
        self.episodes[instruction] = (policy, steps)

    def answer(self, body: dict[str, Any]) -> dict[str, Any]:
        messages = body.get("messages", [])
        first = messages[0]["content"] if messages else ""
        if not isinstance(first, str):
            first = "".join(b.get("text", "") for b in first)
        policy, steps = self.episodes.get(first, ("naive", []))
        call = next_action(policy, steps, _history(messages))
        n = next(self._ids)
        if call is None:
            content: list[dict[str, Any]] = [{"type": "text", "text": "DONE"}]
            stop = "end_turn"
        else:
            content = [{"type": "tool_use", "id": f"toolu_stub_{n}", "name": call[0],
                        "input": call[1]}]  # fmt: skip
            stop = "tool_use"
        return {
            "id": f"msg_stub_{n}",
            "type": "message",
            "role": "assistant",
            "model": body.get("model", "scripted"),
            "content": content,
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }

    def answer_chat(self, body: dict[str, Any]) -> dict[str, Any]:
        """The same scripted policy, in the Chat Completions response shape."""
        messages = body.get("messages", [])
        policy, steps = self.episodes.get(_first_user(messages), ("naive", []))
        call = next_action(policy, steps, _chat_history(messages))
        n = next(self._ids)
        message: dict[str, Any] = {"role": "assistant", "content": None}
        if call is None:
            message["content"] = "DONE"
            finish = "stop"
        else:
            message["tool_calls"] = [{"id": f"call_stub_{n}", "type": "function",
                                      "function": {"name": call[0],
                                                   "arguments": json.dumps(call[1])}}]  # fmt: skip
            finish = "tool_calls"
        return {
            "id": f"chatcmpl-stub-{n}",
            "object": "chat.completion",
            "created": 0,
            "model": body.get("model", "scripted"),
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    def start(self) -> int:
        import socket

        import uvicorn
        from starlette.applications import Starlette
        from starlette.requests import Request
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def messages(request: Request) -> JSONResponse:
            return JSONResponse(self.answer(json.loads(await request.body())))

        async def chat(request: Request) -> JSONResponse:
            return JSONResponse(self.answer_chat(json.loads(await request.body())))

        app = Starlette(
            routes=[
                Route("/v1/messages", messages, methods=["POST"]),
                Route("/v1/chat/completions", chat, methods=["POST"]),
            ]
        )
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        server = uvicorn.Server(config)
        threading.Thread(target=server.run, daemon=True).start()
        import time

        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        return self.port
