"""The proxy's connection to the server behind it.

One background task owns the client, so it is opened and closed in the same task. When
the connection closes, the task opens a new one with growing pauses; the proxy keeps
running. An error answer or a time-out is not a closed connection: other calls may be in
flight on it, and closing it would make their outcome unknown.
"""

from __future__ import annotations

import contextlib
import warnings
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
import mcp_types as types
from mcp import Client
from mcp.shared.exceptions import MCPError

from oncecall.target import first_error

ClientFactory = Callable[[], Client]
FIRST_PAUSE, LONGEST_PAUSE = 0.2, 30.0


class NotReachable(Exception):
    """The server cannot be reached; nothing was sent."""


class Upstream:
    """``wait``: how long a call waits for a lost connection. ``idle``: a connection that
    was silent this long is checked before it is used."""

    def __init__(self, factory: ClientFactory, wait: float = 5.0, idle: float = 1.0) -> None:
        self.factory, self.wait, self.idle = factory, wait, idle
        self.client: Client | None = None
        self._ready = anyio.Event()
        self._broken = anyio.Event()
        self._wanted = anyio.Event()
        self._heard = 0.0  # when the server last answered
        self._works = False  # it answered on the current connection
        self._why = "not connected"

    async def _own(self, *, task_status: Any = anyio.TASK_STATUS_IGNORED) -> None:
        started = False
        pause = FIRST_PAUSE
        while True:
            try:
                async with self.factory() as client:
                    self.client, self._broken = client, anyio.Event()
                    self._heard, self._works = anyio.current_time(), False
                    self._ready.set()
                    if not started:
                        task_status.started()
                        started = True
                    await self._broken.wait()
            except Exception as exc:
                self._why = first_error(exc)
                if not started:
                    raise NotReachable(self._why) from exc
            if self.client is not None:
                self.client, self._ready = None, anyio.Event()
            if self._works:
                pause = FIRST_PAUSE
            # A call that waits for the server cuts a long pause short.
            await anyio.sleep(min(pause, FIRST_PAUSE))
            self._wanted = anyio.Event()
            with anyio.move_on_after(max(pause - FIRST_PAUSE, 0)):
                await self._wanted.wait()
            pause = min(pause * 2, LONGEST_PAUSE)

    @contextlib.asynccontextmanager
    async def started(self) -> AsyncIterator[Upstream]:
        """Connect, and stay connected inside this block. ``NotReachable`` (in an exception
        group) if the first connection fails."""
        async with anyio.create_task_group() as tg:
            await tg.start(self._own)
            try:
                yield self
            finally:
                tg.cancel_scope.cancel()

    async def _alive(self, client: Client) -> bool:
        """Ask the server for a sign of life. Any answer counts, and so does silence: a busy
        server is not a closed connection."""
        try:
            with anyio.move_on_after(self.wait / 2) as asked, warnings.catch_warnings():
                warnings.simplefilter("ignore")  # newer protocol versions have no ping
                await client.send_ping()
            if asked.cancelled_caught:
                return True
        except MCPError as exc:
            return exc.code in (types.METHOD_NOT_FOUND, types.REQUEST_TIMEOUT)
        except Exception:
            return False
        self._answered(client)
        return True

    def _answered(self, client: Client) -> None:
        if client is self.client:
            self._heard, self._works = anyio.current_time(), True

    async def get(self) -> Client:
        """A client whose connection is open as far as anyone can tell, or
        ``NotReachable``."""
        with anyio.move_on_after(self.wait):
            while True:
                self._wanted.set()
                await self._ready.wait()
                client = self.client
                if client is None:
                    await anyio.lowlevel.checkpoint()
                    continue
                if anyio.current_time() - self._heard <= self.idle or await self._alive(client):
                    return client
                if client is self.client:
                    self._why = "the connection was closed"
                    self._broken.set()
                    await anyio.sleep(0.01)
        raise NotReachable(self._why)

    async def ask(self, request: Callable[[Client], Any]) -> Any:
        """One request to the server; the next one checks the connection if this fails."""
        client = await self.get()
        try:
            result = await request(client)
        except Exception as exc:
            answered = isinstance(exc, MCPError) and exc.code not in (
                types.CONNECTION_CLOSED,
                types.REQUEST_TIMEOUT,
            )
            if answered:
                self._answered(client)
            elif client is self.client:
                self._heard = float("-inf")
            raise
        self._answered(client)
        return result

    async def call(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        result: types.CallToolResult = await self.ask(lambda c: c.call_tool(name, arguments))
        return result
