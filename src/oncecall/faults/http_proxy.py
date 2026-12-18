"""A fault-injecting HTTP proxy in front of a Streamable HTTP MCP server.

The first ``tools/call`` request passes through to the server, so its effect
happens. The proxy waits for the server's complete response and then, depending
on the fault, does one of these:

- ``none``: forwards the response.
- ``timeout_after_commit``: holds the response for ``delay`` seconds, then forwards it.
- ``lost_response``: starts a 200 event stream and drops the connection before any
  event, which is what a client sees when a stream breaks (MCP 2026-07-28).
- ``error_after_commit``: answers 502 Bad Gateway instead.

Two faults concern delivery rather than the response:

- ``duplicate_delivery``: forwards the call and its response normally, then delivers
  the same request (same body, same JSON-RPC id, same session) a second time, as a
  network layer with at-least-once delivery may. The second response is discarded.
- ``late_commit``: holds the call without forwarding it and answers 504 Gateway
  Timeout, so the client gives up while the request is still in flight; the held
  request reaches the server later, after any retry the client made.

The second delivery happens when ``POST /__oncecall/release`` is called, or by itself
``delay`` seconds later when the fault was set on the command line. ``POST
/__oncecall/arm`` with ``{"fault": ...}`` arms a fault again for the next
``tools/call``; ``oncecall check`` uses both to take a snapshot between deliveries.

Every request is logged as one JSON line (method, JSON-RPC id, tool, session id and
whether a fault was applied), so a run can tell how often a tool call arrived and
whether it came with the same request id or after a new ``initialize``.

    python -m oncecall.faults.http_proxy --upstream http://127.0.0.1:8001 --port 8002 \\
        --fault lost_response --log calls.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx2 as httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

FAULTS = (
    "none",
    "timeout_after_commit",
    "lost_response",
    "error_after_commit",
    "duplicate_delivery",
    "late_commit",
)
#: Faults whose second delivery waits for a release.
DELIVERY_FAULTS = ("duplicate_delivery", "late_commit")
ADMIN = "/__oncecall/"
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "transfer-encoding",
    "te",
    "trailer",
    "upgrade",
    "host",
    "content-length",
}


class DroppedConnection(Exception):
    """Raised after the response has started, so the server closes the connection."""


def _rpc(body: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(body)
    except ValueError:
        return []
    return [d for d in (data if isinstance(data, list) else [data]) if isinstance(d, dict)]


def make_app(upstream: str, fault: str, delay: float, log: Path) -> Starlette:
    """The proxy as an ASGI app; the fault applies to the first ``tools/call`` only.

    A fault set here releases a held delivery by itself after ``delay`` seconds; one
    armed through ``/__oncecall/arm`` waits for ``/__oncecall/release``.
    """
    if fault not in FAULTS:
        raise ValueError(f"unknown fault {fault!r}")
    tasks: set[asyncio.Future[None]] = set()
    state: dict[str, Any] = {"seq": 0, "faulted": False, "fault": fault, "auto": True}
    held: dict[str, Any] = {}
    client = httpx.AsyncClient(base_url=upstream, timeout=None)

    def record(entry: dict[str, Any]) -> None:
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    def log_request(
        http: str, messages: list[dict[str, Any]], session: str | None, applied: str | None
    ) -> None:
        call = next((m for m in messages if m.get("method") == "tools/call"), None)
        state["seq"] += 1
        record(
            {
                "seq": state["seq"],
                "t": round(time.monotonic(), 3),
                "http": http,
                "methods": [m.get("method") for m in messages],
                "ids": [m.get("id") for m in messages if "id" in m],
                "tool": (call or {}).get("params", {}).get("name"),
                "arguments": (call or {}).get("params", {}).get("arguments"),
                "session": session,
                "fault": applied,
            }
        )

    async def deliver_held() -> dict[str, Any]:
        """Send the held request to the server and discard the response."""
        req = held.pop("request", None)
        if req is None:
            return {"released": False}
        log_request(req["method"], _rpc(req["body"]), req["session"], f"{req['fault']}:second")
        resp = await client.request(
            req["method"], req["path"], params=req["params"], headers=req["headers"],
            content=req["body"],
        )  # fmt: skip
        return {"released": True, "status": resp.status_code}

    async def release_later(seconds: float) -> None:
        await asyncio.sleep(seconds)
        await deliver_held()

    async def admin(request: Request) -> Response:
        if request.url.path == ADMIN + "arm":
            new = (await request.json()).get("fault", "none")
            if new not in FAULTS:
                return JSONResponse({"error": f"unknown fault {new!r}"}, status_code=400)
            state.update(fault=new, faulted=False, auto=False)
            held.clear()
            return JSONResponse({"armed": new})
        if request.url.path == ADMIN + "release":
            return JSONResponse(await deliver_held())
        return JSONResponse({"error": "unknown admin path"}, status_code=404)

    async def proxy(request: Request) -> Response:
        if request.url.path.startswith(ADMIN):
            return await admin(request)
        body = await request.body()
        messages = _rpc(body)
        call = next((m for m in messages if m.get("method") == "tools/call"), None)
        fault = state["fault"]
        apply = call is not None and fault != "none" and not state["faulted"]
        if apply:
            state["faulted"] = True
        session = request.headers.get("mcp-session-id")
        log_request(request.method, messages, session, fault if apply else None)
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP}
        if apply and fault in DELIVERY_FAULTS:
            held["request"] = {
                "method": request.method, "path": request.url.path,
                "params": dict(request.query_params), "headers": headers, "body": body,
                "session": session, "fault": fault,
            }  # fmt: skip
            if state["auto"]:
                tasks.add(asyncio.ensure_future(release_later(delay)))
            if fault == "late_commit":  # the client gives up; the request is in flight
                return Response(b"Gateway Timeout", status_code=504)
        upstream_req = client.build_request(
            request.method,
            request.url.path,
            params=request.query_params,
            headers=headers,
            content=body,
        )
        resp = await client.send(upstream_req, stream=True)
        out_headers = {k: v for k, v in resp.headers.items() if k.lower() not in HOP_BY_HOP}
        if not apply or fault == "duplicate_delivery":

            async def relay() -> Any:
                try:
                    async for chunk in resp.aiter_raw():
                        yield chunk
                finally:
                    await resp.aclose()

            return StreamingResponse(relay(), status_code=resp.status_code, headers=out_headers)
        content = await resp.aread()  # the server has finished: the effect happened
        await resp.aclose()
        if fault == "timeout_after_commit":
            await asyncio.sleep(delay)
            return Response(content, status_code=resp.status_code, headers=out_headers)
        if fault == "error_after_commit":
            return Response(b"Bad Gateway", status_code=502)

        async def broken() -> Any:  # lost_response
            yield b": stream opened\n\n"
            raise DroppedConnection("response dropped after commit")

        return StreamingResponse(
            broken(), status_code=200, headers={"content-type": "text/event-stream"}
        )

    methods = ["GET", "POST", "DELETE"]
    return Starlette(routes=[Route("/{path:path}", proxy, methods=methods)])


@contextlib.contextmanager
def running(upstream: str, log: Path, fault: str = "none") -> Iterator[str]:
    """Run the proxy as a local subprocess in front of ``upstream``; yield its base URL."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    proc = subprocess.Popen(
        [sys.executable, "-m", "oncecall.faults.http_proxy", "--upstream", upstream,
         "--port", str(port), "--fault", fault, "--log", str(log)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        end = time.monotonic() + 30
        while True:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            if time.monotonic() > end or proc.poll() is not None:
                raise RuntimeError("the fault proxy did not start")
            time.sleep(0.2)
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def control(base: str) -> Callable[[str], Awaitable[None]]:
    """``arm:<fault>`` or ``release`` against a running proxy (for ``oncecall check``)."""

    async def act(action: str) -> None:
        async with httpx.AsyncClient(base_url=base, timeout=60) as c:
            if action.startswith("arm:"):
                r = await c.post(ADMIN + "arm", json={"fault": action[4:]})
            else:
                r = await c.post(ADMIN + "release")
            r.raise_for_status()

    return act


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m oncecall.faults.http_proxy")
    ap.add_argument("--upstream", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--fault", choices=FAULTS, default="none")
    ap.add_argument("--delay", type=float, default=8.0)
    ap.add_argument("--log", type=Path, required=True)
    args = ap.parse_args()
    app = make_app(args.upstream, args.fault, args.delay, args.log)
    uvicorn.run(
        app, host="127.0.0.1", port=args.port, log_level="warning", timeout_graceful_shutdown=1
    )


if __name__ == "__main__":
    main()
