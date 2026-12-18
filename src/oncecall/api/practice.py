"""Practice servers: the simulated services as MCP servers on the demo, one world per
sandbox, so that a visitor can point ``oncecall check`` (or their own agent) at them.

    POST /api/practice                              -> {"sandbox": "<id>", ...}
    /practice/{sandbox}/{service}/{mode}/mcp        Streamable HTTP, stateless, JSON

A sandbox is created only by ``POST /api/practice``; each (service, mode) inside it is
its own world, built on first use with :func:`oncecall.world.mcp_server.make_world_server`.
Every service is simulated: no real payment, order or message is ever made.

Limits (all in memory, nothing stored): a sandbox ends after 30 minutes without a
call; at most 200 sandboxes at once; at most 500 requests per sandbox; a per-minute
limit per client for creating sandboxes and for requests. Clients are identified as in
the playground (``client_of``), only for these limits.
"""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import anyio
from anyio.abc import TaskGroup, TaskStatus
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import Receive, Scope, Send

from oncecall.world.mcp_server import make_world_server
from oncecall.world.services import SERVICES, Service, ServiceMode

IDLE_SECONDS = 30 * 60
MAX_SANDBOXES = 200
MAX_CALLS = 500

#: Which ``oncecall check --preset`` fits which practice service.
PRESET_OF = {"payments": "payments", "orders": "orders", "notify": "email"}


class PracticeError(Exception):
    """A request the practice servers refuse, with its HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class World:
    """One simulated service and the MCP session manager that serves it."""

    service: Service
    manager: StreamableHTTPSessionManager
    stop: anyio.Event


@dataclass
class Sandbox:
    """A visitor's set of worlds, created by ``POST /api/practice``."""

    last_used: float
    calls: int = 0
    worlds: dict[tuple[str, str], World] = field(default_factory=dict)


async def _host(manager: StreamableHTTPSessionManager, stop: anyio.Event,
                *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:  # fmt: skip
    async with manager.run():
        task_status.started()
        await stop.wait()


class Practice:
    """The sandboxes and their worlds. ``lifespan`` must be running (the app's lifespan
    enters it) before any world can be served."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        idle_seconds: float = IDLE_SECONDS,
        max_sandboxes: int = MAX_SANDBOXES,
        max_calls: int = MAX_CALLS,
    ) -> None:
        self.clock = clock
        self.idle_seconds, self.max_sandboxes, self.max_calls = (
            idle_seconds, max_sandboxes, max_calls)  # fmt: skip
        self.sandboxes: dict[str, Sandbox] = {}
        self.lock = anyio.Lock()
        self.tg: TaskGroup | None = None

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """Owns the task group in which every world's session manager runs."""
        async with anyio.create_task_group() as tg:
            self.tg = tg
            try:
                yield
            finally:
                self.tg = None
                for box in self.sandboxes.values():
                    for world in box.worlds.values():
                        world.stop.set()
                self.sandboxes.clear()
                tg.cancel_scope.cancel()

    def _sweep(self) -> None:
        now = self.clock()
        for sid in [s for s, b in self.sandboxes.items() if now - b.last_used >= self.idle_seconds]:
            for world in self.sandboxes.pop(sid).worlds.values():
                world.stop.set()

    async def create(self) -> str:
        """A new sandbox id, or :class:`PracticeError` 429 when all places are taken."""
        async with self.lock:
            self._sweep()
            if len(self.sandboxes) >= self.max_sandboxes:
                raise PracticeError(429, "all practice sandboxes are in use; try again later")
            sid = secrets.token_hex(8)
            self.sandboxes[sid] = Sandbox(last_used=self.clock())
            return sid

    async def world(self, sid: str, service: str, mode: str) -> World:
        """The world for one request; counts the request against the sandbox."""
        if service not in SERVICES:
            raise PracticeError(404, f"no service {service!r}; one of {sorted(SERVICES)}")
        if mode not in {m.value for m in ServiceMode}:
            raise PracticeError(404, f"no mode {mode!r}; one of {[m.value for m in ServiceMode]}")
        async with self.lock:
            self._sweep()
            box = self.sandboxes.get(sid)
            if box is None:
                raise PracticeError(404, "no such sandbox (it may have expired); make a new one")
            if box.calls >= self.max_calls:
                raise PracticeError(429, f"this sandbox has used its {self.max_calls} requests")
            if self.tg is None:
                raise PracticeError(503, "practice servers are not running")
            box.calls += 1
            box.last_used = self.clock()
            world = box.worlds.get((service, mode))
            if world is None:
                server, svc = make_world_server(service, ServiceMode(mode))
                manager = StreamableHTTPSessionManager(
                    app=server._lowlevel_server,
                    json_response=True,
                    stateless=True,
                    # Public, simulated and unauthenticated by design: any Host is fine.
                    security_settings=TransportSecuritySettings(
                        enable_dns_rebinding_protection=False
                    ),
                )
                world = World(svc, manager, anyio.Event())
                await self.tg.start(_host, manager, world.stop)
                box.worlds[(service, mode)] = world
            return world


async def _send_json(send: Send, status: int, body: dict[str, Any]) -> None:
    raw = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": raw})


def practice_app(practice: Practice, allow: Callable[[Scope], bool]) -> Callable[..., Any]:
    """ASGI app for ``/practice``. ``allow(scope)`` applies the per-client limit."""

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # pragma: no cover - lifespan is handled by the parent
            return
        path: str = scope["path"]
        root: str = scope.get("root_path", "")
        if root and path.startswith(root):
            path = path[len(root) :]
        parts = [p for p in path.split("/") if p]
        if len(parts) != 4 or parts[3] != "mcp":
            await _send_json(send, 404, {"detail": "use /practice/{sandbox}/{service}/{mode}/mcp"})
            return
        if not allow(scope):
            await _send_json(send, 429, {"detail": "too many requests; try again in a minute"})
            return
        try:
            world = await practice.world(*parts[:3])
        except PracticeError as exc:
            await _send_json(send, exc.status, {"detail": str(exc)})
            return
        await world.manager.handle_request(scope, receive, send)

    return app
