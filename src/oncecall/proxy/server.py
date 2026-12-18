"""``oncecall proxy``: an MCP server in front of another MCP server.

Listed write tools go through the reference protocol (DESIGN.md); everything else
passes through. In ``observe`` mode the proxy forwards every call and only records
what it would have done ("would replay", "would hold"), so it can run in shadow
before it enforces.

What the caller sees:
- a first call: the upstream result;
- a repeat of a finished operation: the first result again, marked
  ``_meta["oncecall/status"] = "replayed"``;
- anything the proxy refused to send: an error result naming the reason (conflict,
  in progress, held for a human, approval needed, store down) and the operation key.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
import mcp_types as types
from mcp import Client
from mcp.server import Server

from oncecall.core.keys import operation_key, request_hash
from oncecall.core.log import DecisionLog
from oncecall.core.protocol import Kind, Operation, Outcome, State, Status
from oncecall.core.runner import AsyncRunner
from oncecall.core.store import Store
from oncecall.proxy.approvals import ApprovalQueue
from oncecall.proxy.config import ProtectedTool, ProxyConfig

ClientFactory = Callable[[], Client]
META = "oncecall/status"


class Upstream:
    """The upstream client, owned by one background task (``started``) so that it is
    opened and closed in the same task, and reopened after a failure: a broken stream
    can leave a client unusable. Calls may come from any task."""

    def __init__(self, factory: ClientFactory) -> None:
        self.factory = factory
        self.client: Client | None = None
        self._ready = anyio.Event()
        self._broken = anyio.Event()

    async def _own(self, *, task_status: Any = anyio.TASK_STATUS_IGNORED) -> None:
        started = False
        while True:
            async with self.factory() as client:
                self.client = client
                self._broken = anyio.Event()
                self._ready.set()
                if not started:
                    task_status.started()
                    started = True
                await self._broken.wait()
                self._ready = anyio.Event()
                self.client = None

    @contextlib.asynccontextmanager
    async def started(self) -> AsyncIterator[Upstream]:
        async with anyio.create_task_group() as tg:
            await tg.start(self._own)
            try:
                yield self
            finally:
                tg.cancel_scope.cancel()

    async def get(self) -> Client:
        await self._ready.wait()
        if self.client is None:  # pragma: no cover - only between a failure and reopening
            raise RuntimeError("upstream not connected")
        return self.client

    async def call(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        client = await self.get()
        try:
            return await client.call_tool(name, arguments)
        except Exception:
            if client is self.client:
                self._broken.set()
            raise


def _dump(result: types.CallToolResult) -> dict[str, Any]:
    return result.model_dump(mode="json", by_alias=True, exclude_none=True)


def _load(data: dict[str, Any], status: str) -> types.CallToolResult:
    result = types.CallToolResult.model_validate(data)
    meta = dict(result.meta or {})
    meta[META] = status
    return result.model_copy(update={"meta": meta})


def _refusal(text: str, status: str, key: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"{text} (operation {key[:16]})")],
        is_error=True,
        _meta={META: status, "oncecall/key": key},
    )


def _found(result: types.CallToolResult) -> bool:
    """A read-back result shows the effect if it holds anything."""
    if result.is_error:
        return False
    data = result.structured_content
    if isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    if data is not None:
        return bool(data)
    texts = [getattr(c, "text", "") for c in result.content]
    return any(t.strip() not in ("", "[]", "{}", "null") for t in texts)


class Proxy:
    def __init__(
        self,
        cfg: ProxyConfig,
        upstream: Upstream,
        store: Store,
        approvals: ApprovalQueue | None = None,
        log: DecisionLog | None = None,
    ) -> None:
        self.cfg, self.upstream, self.store = cfg, upstream, store
        self.approvals = approvals or ApprovalQueue()
        self.log = log or DecisionLog()

    def key_for(self, tool: ProtectedTool, args: dict[str, Any]) -> str:
        visible = {k: v for k, v in args.items() if k != tool.key_argument}
        return operation_key(tool.name, visible, task=self.cfg.tenant, effect=tool.name,
                             business_key=tool.business_key or None, scope=tool.scope,
                             tenant=self.cfg.tenant)  # fmt: skip

    async def list_tools(self) -> types.ListToolsResult:
        client = await self.upstream.get()
        return await client.list_tools()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        tool = self.cfg.tools.get(name)
        if tool is None:
            return await self.upstream.call(name, arguments)
        args = {k: v for k, v in arguments.items() if k != tool.key_argument}
        key = self.key_for(tool, args)
        if self.cfg.mode == "observe":
            return await self._observe(tool, key, args)
        if tool.irreversible and not self.approvals.approved(key):
            rec = self.store.get(key)
            if rec is None:
                self.approvals.request(key, name, args)
                self.log.append({"event": "approval_requested", "key": key, "tool": name})
                return _refusal("approval needed: run `oncecall approve " + key + "`",
                                "approval_needed", key)  # fmt: skip
        op = Operation(key, request_hash(name, args), args, deadline=0.0)

        async def send(dk: str | None, a: dict[str, Any]) -> Outcome:
            payload = dict(a)
            if tool.key_argument and dk is not None:
                payload[tool.key_argument] = dk
            try:
                result = await self.upstream.call(name, payload)
            except Exception as exc:  # time-out, reset, protocol error: ambiguous
                return Outcome(Kind.AMBIGUOUS, reason=f"{type(exc).__name__}: {exc}"[:200])
            if result.is_error:
                kind = Kind.NOT_EXECUTED if tool.error_means == "not_executed" else Kind.AMBIGUOUS
                return Outcome(kind, _dump(result), reason="error result")
            return Outcome(Kind.SUCCESS, _dump(result))

        async def read_back(a: dict[str, Any]) -> Any:
            rb = tool.read_back or {}
            rb_args = {k: (v.format(**a) if isinstance(v, str) else v)
                       for k, v in rb.get("arguments", {}).items()}  # fmt: skip
            result = await self.upstream.call(rb["tool"], rb_args)
            return _dump(result) if _found(result) else None

        runner = AsyncRunner(self.store, send, read_back, self.log)
        result = await runner.call(tool.protocol, op)
        if result.status is Status.SUCCESS:
            return _load(result.response, "executed")
        if result.status is Status.REPLAYED:
            return _load(result.response, "replayed")
        if result.status is Status.FAILED:
            if result.response:  # the service's own error result
                return _load(result.response, "failed")
            return _refusal(f"not executed: {result.detail or 'refused'}", "failed", key)
        texts = {
            Status.CONFLICT: "refused: same operation with different arguments",
            Status.IN_PROGRESS: "in progress in another call; try again shortly",
            Status.HELD: "held: the outcome is unknown; a person must check the service "
            "and run `oncecall release`",
            Status.LOST_LEASE: "taken over by another worker; try again",
            Status.STORE_DOWN: "refused: the proxy's store is unreachable, nothing was sent",
        }
        return _refusal(texts[result.status], result.status.value, key)

    async def _observe(
        self, tool: ProtectedTool, key: str, args: dict[str, Any]
    ) -> types.CallToolResult:
        """Shadow mode: forward, and record what enforce mode would have done."""
        from oncecall.core.protocol import Record

        rec = self.store.get(key)
        if rec is not None and rec.state is State.DONE:
            would = "would_replay"
        elif rec is not None and rec.state in (State.UNKNOWN, State.SENT, State.CLAIMED):
            would = "would_hold_or_wait"
        else:
            would = "would_execute"
        self.log.append({"event": would, "key": key, "tool": tool.name})
        try:
            result = await self.upstream.call(tool.name, args)
        except Exception:
            self.log.append({"event": "observed_ambiguous", "key": key, "tool": tool.name})
            raise
        if rec is None:
            self.store.claim(Record(key, request_hash(tool.name, args), State.DONE, 1, 0.0,
                                    response=_dump(result)))  # fmt: skip
        meta = dict(result.meta or {})
        meta[META] = f"observed:{would}"
        return result.model_copy(update={"meta": meta})


def build_server(proxy: Proxy, name: str = "oncecall-proxy") -> Server[Any]:
    async def on_list_tools(ctx: Any, params: Any) -> types.ListToolsResult:
        return await proxy.list_tools()

    async def on_call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
        return await proxy.call_tool(params.name, dict(params.arguments or {}))

    return Server(name, on_list_tools=on_list_tools, on_call_tool=on_call_tool)


def open_store(spec: str) -> Store:
    """``postgresql://...`` for Postgres; anything else is a SQLite path (or :memory:)."""
    if spec.startswith(("postgresql://", "postgres://")):
        from oncecall.core.store_postgres import PostgresStore

        return PostgresStore(spec)
    from oncecall.core.store import SQLiteStore

    return SQLiteStore(spec)


async def serve(
    proxy: Proxy, transport: str = "stdio", host: str = "127.0.0.1", port: int = 8100
) -> None:
    """Serve the proxy over stdio or Streamable HTTP until stopped."""
    server = build_server(proxy)
    async with proxy.upstream.started():
        if transport == "stdio":
            from mcp.server.stdio import stdio_server

            async with stdio_server() as (read, write):
                await server.run(read, write, server.create_initialization_options())
        else:
            import uvicorn

            app = server.streamable_http_app(host=host)
            config = uvicorn.Config(app, host=host, port=port, log_level="warning")
            await uvicorn.Server(config).serve()
