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

An error answer proves nothing: a server may act and then fail (``answers``).
"""

from __future__ import annotations

import shlex
import time
from collections.abc import Callable
from typing import Any

import mcp_types as types
from mcp import Client
from mcp.server import Server
from mcp.shared.exceptions import MCPError

from oncecall.core.keys import about, approval_key, operation_key, request_hash
from oncecall.core.log import DecisionLog
from oncecall.core.protocol import Kind, Operation, Outcome, State, Status, Unclear
from oncecall.core.runner import AsyncRunner
from oncecall.core.store import Store, is_postgres
from oncecall.proxy import answers
from oncecall.proxy.approvals import ApprovalQueue
from oncecall.proxy.config import ProtectedTool, ProxyConfig
from oncecall.proxy.upstream import NotReachable, Upstream
from oncecall.target import all_tools

META = "oncecall/status"
#: Codes the SDK raises itself when no answer came. A server may use the same numbers;
#: then its error counts as no answer, which is the careful reading.
NO_ANSWER = (types.CONNECTION_CLOSED, types.REQUEST_TIMEOUT)
STORE_DOWN = "refused: the proxy's store is unreachable, nothing was sent"


def _dump(result: types.CallToolResult) -> dict[str, Any]:
    return result.model_dump(mode="json", by_alias=True, exclude_none=True)


def _load(data: dict[str, Any], status: str) -> types.CallToolResult:
    result = types.CallToolResult.model_validate(data)
    meta = dict(result.meta or {})
    meta[META] = status
    return result.model_copy(update={"meta": meta})


def _refusal(text: str, status: str, key: str = "") -> types.CallToolResult:
    meta = {META: status, "oncecall/key": key} if key else {META: status}
    shown = f"{text} (operation {key[:16]})" if key else text
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=shown)], is_error=True, _meta=meta
    )


def _error(text: str) -> types.CallToolResult:
    content: list[types.ContentBlock] = [types.TextContent(type="text", text=text)]
    return types.CallToolResult(content=content, is_error=True)


def _said(error: str) -> str:
    if not error:
        return ""
    return (
        f'. The server answered: "{error[:300]}". If that text proves that nothing '
        "happened, name it in rejected_text"
    )


class Proxy:
    def __init__(
        self,
        cfg: ProxyConfig,
        upstream: Upstream,
        store: Store,
        approvals: ApprovalQueue | None = None,
        log: DecisionLog | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.cfg, self.upstream, self.store = cfg, upstream, store
        self.approvals = approvals or ApprovalQueue()
        self.log = log or DecisionLog()
        self.clock = clock
        self._next_purge = 0.0
        self._schemas: dict[str, Any] = {}
        self._schemas_of: Client | None = None

    def key_for(self, tool: ProtectedTool, args: dict[str, Any]) -> str:
        visible = {k: v for k, v in args.items() if k != tool.key_argument}
        return operation_key(tool.name, visible, task=self.cfg.tenant, effect=tool.name,
                             business_key=tool.business_key or None, scope=tool.scope,
                             tenant=self.cfg.tenant)  # fmt: skip

    async def list_tools(self, cursor: str | None = None) -> types.ListToolsResult:
        listed = await self.upstream.ask(lambda c: c.list_tools(cursor=cursor))
        protected = self.cfg.tools if self.cfg.mode == "enforce" else {}
        # The answer may be the look-up's or a person's, which has another shape than
        # the tool's own.
        tools = [
            t.model_copy(update={"output_schema": None}) if t.name in protected else t
            for t in listed.tools
        ]
        result: types.ListToolsResult = listed.model_copy(update={"tools": tools})
        return result

    def _purge(self) -> None:
        """At most once an hour, delete what is older than ``retention_days``."""
        now = self.clock()
        if self.cfg.retention_days is None or now < self._next_purge:
            return
        self._next_purge = now + 3600
        before = now - self.cfg.retention_days * 86400
        try:
            deleted = self.store.purge(before)
            self.approvals.purge(before)
        except Exception:  # the store is down: the call itself will say so
            return
        if deleted:
            self.log.append({"event": "purged", "records": deleted})

    def _command(self, name: str, key: str) -> str:
        return f"oncecall {name} {key} --config {shlex.quote(self.cfg.path or 'CONFIG')}"

    def _release_advice(self, key: str) -> str:
        run = self._command("release", key)
        return (
            f"a person must check the service, then run `{run} --verified completed` if it "
            "happened, or the same with `--verified not-executed` if it did not"
        )

    def _needs_approval(self, tool: ProtectedTool, key: str, args: dict[str, Any]) -> str | None:
        """The id to approve, or None. A failed call that comes back with other arguments
        needs a new approval, because the first one was given for the old arguments."""
        ask = approval_key(key, request_hash(tool.name, args))
        if not tool.irreversible or self.approvals.approved(ask):
            return None
        rec = self.store.get(key)
        if rec is not None and rec.state is not State.FAILED:
            return None  # the protocol replays, waits, holds or refuses it
        self.approvals.request(ask, tool.name, args)
        return ask

    async def _argument_problem(self, tool: ProtectedTool, args: dict[str, Any]) -> str | None:
        """Check the arguments against the tool's schema, with the key filled in."""
        client = await self.upstream.get()
        if client is not self._schemas_of or tool.name not in self._schemas:
            try:
                listed = await all_tools(client)
            except Exception:  # no list, no check: the call itself decides
                return None
            self._schemas = {t.name: t.input_schema for t in listed}
            self._schemas_of = client
        payload = {**args, tool.key_argument: "oc-key"} if tool.key_argument else args
        return answers.argument_problem(self._schemas.get(tool.name), payload)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        tool = self.cfg.tools.get(name)
        if tool is None:
            return await self.upstream.call(name, arguments)
        args = {k: v for k, v in arguments.items() if k != tool.key_argument}
        try:
            key = self.key_for(tool, args)
        except ValueError as exc:  # a business key field is missing
            return _refusal(f"invalid arguments, nothing was sent: {exc}", "invalid_arguments")
        self._purge()
        if self.cfg.mode == "observe":
            return await self._observe(tool, key, args)
        try:
            problem = await self._argument_problem(tool, args)
        except NotReachable as exc:
            if not self._finished(key):  # a finished call is replayed without the server
                text = f"the server is not reachable, nothing was sent; try again later ({exc})"
                return _refusal(text, "not_reachable", key)
            problem = None
        if problem:
            text = f"invalid arguments, nothing was sent: {problem}"
            return _refusal(text, "invalid_arguments", key)
        try:
            ask = self._needs_approval(tool, key, args)
        except Exception:  # fail closed
            return _refusal(STORE_DOWN, Status.STORE_DOWN.value, key)
        if ask:
            self.log.append({"event": "approval_requested", "key": key, "tool": name})
            run = self._command("approve", ask)
            text = f"approval needed, nothing was sent: a person must run `{run} --by NAME`"
            return _refusal(text, "approval_needed", key)
        what = about(name, args, tool.business_key or None)
        op = Operation(key, request_hash(name, args), args, deadline=0.0, about=what)
        last_error = ""

        async def send(dk: str | None, a: dict[str, Any]) -> Outcome:
            payload = dict(a)
            if tool.key_argument and dk is not None:
                payload[tool.key_argument] = dk
            nonlocal last_error
            answered = False
            try:
                result = await self.upstream.call(name, payload)
            except MCPError as exc:
                answered = exc.code not in NO_ANSWER
                result = _error(str(exc))
            except Exception as exc:  # time-out, reset: no answer
                return Outcome(Kind.AMBIGUOUS, reason=f"{type(exc).__name__}: {exc}"[:200])
            else:
                answered = True
            text = answers.text_of(result)
            if answered and answers.any_match(tool.rejected_text, text, a):
                return Outcome(Kind.NOT_EXECUTED, _dump(result), reason=text[:200])
            if not result.is_error:
                return Outcome(Kind.SUCCESS, _dump(result))
            if not answered:
                return Outcome(Kind.AMBIGUOUS, reason=text[:200])
            last_error = text
            kind = Kind.NOT_EXECUTED if tool.error_means == "not_executed" else Kind.AMBIGUOUS
            return Outcome(kind, _dump(result), reason=text[:200], answered=True)

        async def read_back(a: dict[str, Any]) -> Any:
            rb = tool.read_back or {}
            rb_args = {k: answers.fill(v, a) for k, v in rb.get("arguments", {}).items()}
            result = await self.upstream.call(rb["tool"], rb_args)
            found = answers.look_up(
                result, a, rb.get("found_text", []), rb.get("not_found_text", [])
            )
            if isinstance(found, Unclear):
                return found
            return _dump(result) if found else None

        runner = AsyncRunner(self.store, send, read_back, self.log, self.clock)
        result = await runner.call(tool.protocol, op)
        if result.status is Status.SUCCESS:
            return _load(result.response, "executed")
        if result.status is Status.REPLAYED:
            return _load(result.response, "replayed")
        if result.status is Status.FAILED:
            if result.response:  # the service's own error result
                return _load(result.response, "failed")
            return _refusal(f"not executed: {result.detail or 'refused'}", "failed", key)
        first_call = result.detail.rpartition("; ")[2]
        if first_call.endswith("held"):
            first_call += ": " + self._release_advice(key)
        why = _said(last_error) if last_error else f". Reason: {result.detail}"
        texts = {
            Status.CONFLICT: "refused: same operation with different arguments; " + first_call,
            Status.IN_PROGRESS: "in progress in another call; try again shortly",
            Status.HELD: "held: the outcome is unknown; " + self._release_advice(key) + why,
            Status.LOST_LEASE: "taken over by another worker; try again",
            Status.STORE_DOWN: STORE_DOWN,
        }
        return _refusal(texts[result.status], result.status.value, key)

    def _finished(self, key: str) -> bool:
        try:
            rec = self.store.get(key)
        except Exception:
            return False
        return rec is not None and rec.state is State.DONE

    async def _observe(
        self, tool: ProtectedTool, key: str, args: dict[str, Any]
    ) -> types.CallToolResult:
        """Shadow mode: forward, and record what enforce mode would have done."""
        from oncecall.core.protocol import Record

        try:
            rec = self.store.get(key)
        except Exception:  # shadow mode never stands in the way
            self.log.append({"event": "store_down", "key": key, "tool": tool.name})
            return await self.upstream.call(tool.name, args)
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
            self.store.claim(Record(key, request_hash(tool.name, args), State.DONE, 1, self.clock(),
                                    response=_dump(result)))  # fmt: skip
        meta = dict(result.meta or {})
        meta[META] = f"observed:{would}"
        return result.model_copy(update={"meta": meta})


def build_server(proxy: Proxy, name: str = "oncecall-proxy") -> Server[Any]:
    """The proxy as an MCP server. Build it when the upstream is connected: it announces
    only what the server behind it has, and passes on that server's instructions.

    Not forwarded: what the server asks of the client (sampling, elicitation, roots),
    subscriptions, progress and log messages."""
    client = proxy.upstream.client
    has = client.server_capabilities if client else types.ServerCapabilities()

    async def ask(request: Any) -> Any:
        try:
            return await proxy.upstream.ask(request)
        except NotReachable as exc:
            text = f"the server is not reachable, nothing was sent; try again later ({exc})"
            raise MCPError(code=types.INTERNAL_ERROR, message=text) from None

    async def tools(ctx: Any, params: Any) -> types.ListToolsResult:
        try:
            return await proxy.list_tools(params.cursor if params else None)
        except NotReachable as exc:
            text = f"the server is not reachable; try again later ({exc})"
            raise MCPError(code=types.INTERNAL_ERROR, message=text) from None

    async def call(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
        try:
            return await proxy.call_tool(params.name, dict(params.arguments or {}))
        except NotReachable as exc:
            text = f"the server is not reachable, nothing was sent; try again later ({exc})"
            return _refusal(text, "not_reachable")

    def listing(method: str) -> Any:
        async def handler(ctx: Any, params: Any) -> Any:
            cursor = params.cursor if params else None
            return await ask(lambda c: getattr(c, method)(cursor=cursor))

        return handler

    async def read(ctx: Any, params: types.ReadResourceRequestParams) -> Any:
        return await ask(lambda c: c.read_resource(str(params.uri)))

    async def prompt(ctx: Any, params: types.GetPromptRequestParams) -> Any:
        return await ask(lambda c: c.get_prompt(params.name, params.arguments))

    async def complete(ctx: Any, params: types.CompleteRequestParams) -> Any:
        argument = {"name": params.argument.name, "value": params.argument.value}
        context = params.context.arguments if params.context else None
        return await ask(lambda c: c.complete(params.ref, argument, context))

    hooks: dict[str, Any] = {}
    if has.resources:
        hooks |= {
            "on_list_resources": listing("list_resources"),
            "on_list_resource_templates": listing("list_resource_templates"),
            "on_read_resource": read,
        }
    if has.prompts:
        hooks |= {"on_list_prompts": listing("list_prompts"), "on_get_prompt": prompt}
    if has.completions:
        hooks["on_completion"] = complete
    return Server(
        name,
        instructions=client.instructions if client else None,
        on_list_tools=tools,
        on_call_tool=call,
        **hooks,
    )


def open_store(spec: str) -> Store:
    """``postgresql://...`` for Postgres; anything else is a SQLite path (or :memory:)."""
    if is_postgres(spec):
        from oncecall.core.store_postgres import PostgresStore

        return PostgresStore(spec)
    from oncecall.core.store import SQLiteStore

    return SQLiteStore(spec)


async def serve(
    proxy: Proxy, transport: str = "stdio", host: str = "127.0.0.1", port: int = 8100
) -> None:
    """Serve the proxy over stdio or Streamable HTTP until stopped."""
    async with proxy.upstream.started():
        server = build_server(proxy)
        if transport == "stdio":
            from mcp.server.stdio import stdio_server

            async with stdio_server() as (read, write):
                await server.run(read, write, server.create_initialization_options())
        else:
            import uvicorn

            app = server.streamable_http_app(host=host)
            config = uvicorn.Config(app, host=host, port=port, log_level="warning")
            await uvicorn.Server(config).serve()
