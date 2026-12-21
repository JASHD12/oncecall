"""The proxy in front of a whole server (T204): what it forwards, servers that die and
come back, servers that need a key, and the usual first mistakes. Loopback only."""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio
import mcp_types as types
import pytest
from mcp import Client
from mcp.server import MCPServer, Server
from mcp.shared.exceptions import MCPError

from oncecall.cli import main
from oncecall.core.store import MemoryStore, Store
from oncecall.proxy import answers
from oncecall.proxy.config import parse
from oncecall.proxy.server import META, Proxy, build_server
from oncecall.proxy.upstream import Upstream
from oncecall.target import Target, TargetError, all_tools

PAY = {"invoice_id": "inv-1"}
KEY = "s3cret-demo-key"

SERVER = """
import os, sys
from mcp.server import MCPServer

server, truth = MCPServer("bank"), sys.argv[2]
if "need-key" in sys.argv and os.environ.get("DEMO_KEY") != "s3cret-demo-key":
    sys.exit("no key")

@server.tool()
def pay_invoice(invoice_id: str) -> str:
    with open(truth, "a") as f:
        f.write(f"{os.getpid()} {invoice_id}\\n")
    return "paid"

@server.tool()
def pid() -> int:
    return os.getpid()

if sys.argv[1] == "stdio":
    server.run("stdio")
else:
    import uvicorn
    app = server.streamable_http_app()

    async def guarded(scope, receive, send):
        sent = dict(scope.get("headers", [])).get(b"authorization", b"").decode()
        if scope["type"] == "http" and "need-key" in sys.argv and sent != "Bearer s3cret-demo-key":
            await send({"type": "http.response.start", "status": 401, "headers": []})
            await send({"type": "http.response.body", "body": b"unauthorized"})
            return
        await app(scope, receive, send)

    uvicorn.run(guarded, host="127.0.0.1", port=int(sys.argv[1]), log_level="error")
"""


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "server.py"
    path.write_text(SERVER)
    return path


def port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextlib.contextmanager
def http_server(script: Path, truth: Path, at: int, *flags: str) -> Iterator[subprocess.Popen[Any]]:
    env = {**os.environ, "DEMO_KEY": KEY}
    p = subprocess.Popen([sys.executable, str(script), str(at), str(truth), *flags], env=env)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", at), 0.2):
                break
            time.sleep(0.05)
        yield p
    finally:
        p.kill()
        p.wait()


def proxy_to(factory: Any, store: Store | None = None, **options: Any) -> Proxy:
    cfg = parse({"tool": {"pay_invoice": {"offers": "neither", "business_key": ["invoice_id"]}}})
    return Proxy(cfg, Upstream(factory, **options), store or MemoryStore())


def said(r: types.CallToolResult) -> str:
    return str((r.meta or {}).get(META))


# Restarts -------------------------------------------------------------------------------


def test_a_stdio_server_that_dies_is_started_again(script: Path, tmp_path: Path) -> None:
    truth = tmp_path / "truth"
    target = Target(command=[sys.executable, str(script), "stdio", str(truth)])
    proxy = proxy_to(target.factory(10, "legacy"), idle=0.0)

    async def go() -> tuple[int, int, list[str]]:
        async with proxy.upstream.started(), Client(build_server(proxy), mode="legacy") as c:
            first = int(answers.text_of(await c.call_tool("pid", {})))
            os.kill(first, signal.SIGKILL)
            await anyio.sleep(0.1)
            # A protected call right after the crash: sent once, to the new process.
            seen = [said(await c.call_tool("pay_invoice", PAY)) for _ in range(2)]
            return first, int(answers.text_of(await c.call_tool("pid", {}))), seen

    first, second, seen = anyio.run(go)
    assert first != second and seen == ["executed", "replayed"]
    assert truth.read_text().splitlines() == [f"{second} inv-1"]


def test_an_http_server_goes_down_and_comes_back(script: Path, tmp_path: Path) -> None:
    truth, at = tmp_path / "truth", port()
    proxy = proxy_to(Target(url=f"http://127.0.0.1:{at}/mcp").factory(10, "legacy"),
                     wait=0.4, idle=0.0)  # fmt: skip

    async def go() -> list[str]:
        seen = []
        with http_server(script, truth, at):
            stack = contextlib.AsyncExitStack()
            await stack.enter_async_context(proxy.upstream.started())
            client = await stack.enter_async_context(Client(build_server(proxy), mode="legacy"))
            seen.append(said(await client.call_tool("pay_invoice", PAY)))
        for invoice in ("inv-1", "inv-2"):  # the server is down
            r = await client.call_tool("pay_invoice", {"invoice_id": invoice})
            seen.append(said(r))
        assert "nothing was sent" in answers.text_of(r)
        assert "inv-2" not in str(proxy.store.records)  # type: ignore[attr-defined]
        with pytest.raises(MCPError, match="not reachable"):
            await client.list_tools()
        proxy.upstream.wait = 10
        with http_server(script, truth, at):
            seen.append(said(await client.call_tool("pay_invoice", {"invoice_id": "inv-2"})))
            await stack.aclose()
        return seen

    # A finished payment is replayed without the server; a new one is refused, then runs.
    assert anyio.run(go) == ["executed", "replayed", "not_reachable", "executed"]
    assert [ln.split()[1] for ln in truth.read_text().splitlines()] == ["inv-1", "inv-2"]


def test_a_server_restarted_while_nobody_called(script: Path, tmp_path: Path) -> None:
    """The old HTTP session is gone; the payment must not end as held."""
    truth, at = tmp_path / "truth", port()
    proxy = proxy_to(Target(url=f"http://127.0.0.1:{at}/mcp").factory(10, "legacy"), idle=0.0)

    async def go() -> str:
        with http_server(script, truth, at):
            stack = contextlib.AsyncExitStack()
            await stack.enter_async_context(proxy.upstream.started())
            client = await stack.enter_async_context(Client(build_server(proxy), mode="legacy"))
            await client.call_tool("pid", {})
        with http_server(script, truth, at):
            got = said(await client.call_tool("pay_invoice", PAY))
            await stack.aclose()
        return got

    assert anyio.run(go) == "executed" and len(truth.read_text().splitlines()) == 1


def test_an_error_on_one_call_leaves_the_others_alone() -> None:
    """Defect 12: any JSON-RPC error closed the connection, and a payment in flight ended
    as held."""
    paid: list[str] = []
    opened: list[int] = []

    async def tools(ctx: Any, params: Any) -> types.ListToolsResult:
        names = ("pay_invoice", "read")
        return types.ListToolsResult(
            tools=[types.Tool(name=n, input_schema={"type": "object"}) for n in names]
        )

    async def call(ctx: Any, params: Any) -> types.CallToolResult:
        if params.name == "read":
            raise MCPError(code=types.INVALID_PARAMS, message="Invalid arguments for tool read")
        await anyio.sleep(0.2)
        paid.append(params.arguments["invoice_id"])
        return types.CallToolResult(content=[types.TextContent(type="text", text="paid")])

    server = Server("bank", on_list_tools=tools, on_call_tool=call)

    def factory() -> Client:
        opened.append(1)
        return Client(server)

    proxy = proxy_to(factory)
    seen: list[str] = []

    async def go() -> None:
        async with proxy.upstream.started(), Client(build_server(proxy)) as client:

            async def payment() -> None:
                seen.append(said(await client.call_tool("pay_invoice", PAY)))

            async with anyio.create_task_group() as tasks:
                tasks.start_soon(payment)
                await anyio.sleep(0.05)
                with pytest.raises(MCPError, match="Invalid arguments"):
                    await client.call_tool("read", {})

    anyio.run(go)
    assert seen == ["executed"] and paid == ["inv-1"] and opened == [1]


# Forwarding -----------------------------------------------------------------------------


def test_resources_prompts_completions_and_instructions_pass_through() -> None:
    """Defect 5: everything but the first page of tools was gone behind the proxy."""
    server = MCPServer("notes", instructions="Read the policy first.")

    @server.resource("policy://refunds")
    def policy() -> str:
        return "no refunds"

    @server.resource("note://{name}")
    def note(name: str) -> str:
        return f"note {name}"

    @server.prompt()
    def summary(topic: str) -> str:
        return f"Summarise {topic}."

    @server.completion()
    async def complete(ref: Any, argument: Any, context: Any) -> types.Completion:
        return types.Completion(values=[argument.value + "-done"])

    proxy = proxy_to(lambda: Client(server))

    async def go() -> None:
        async with proxy.upstream.started(), Client(build_server(proxy)) as c:
            assert c.instructions == "Read the policy first."
            assert [str(r.uri) for r in (await c.list_resources()).resources] == [
                "policy://refunds"
            ]
            templates = (await c.list_resource_templates()).resource_templates
            assert [t.uri_template for t in templates] == ["note://{name}"]
            read = await c.read_resource("note://a")
            assert getattr(read.contents[0], "text", None) == "note a"
            assert [p.name for p in (await c.list_prompts()).prompts] == ["summary"]
            prompt = await c.get_prompt("summary", {"topic": "refunds"})
            assert "Summarise refunds." in str(prompt.messages[0].content)
            ref = types.PromptReference(type="ref/prompt", name="summary")
            done = await c.complete(ref, {"name": "topic", "value": "re"})
            assert done.completion.values == ["re-done"]
            with pytest.raises(MCPError):
                await c.read_resource("other://x")

    anyio.run(go)


def paged(loop: bool = False) -> Server[Any]:
    async def pages(ctx: Any, params: Any) -> types.ListToolsResult:
        second = bool(params and params.cursor)
        tool = types.Tool(name="b" if second else "a", input_schema={"type": "object"})
        return types.ListToolsResult(tools=[tool], next_cursor="p2" if loop or not second else None)

    return Server("paged", on_list_tools=pages)


def test_every_page_of_the_tool_list_passes_and_only_what_exists_is_announced() -> None:
    proxy = proxy_to(lambda: Client(paged()))

    async def go() -> None:
        async with proxy.upstream.started(), Client(build_server(proxy)) as c:
            assert [t.name for t in await all_tools(c)] == ["a", "b"]
            assert c.server_capabilities.resources is None
            assert c.server_capabilities.prompts is None
        async with Client(paged(loop=True)) as c:  # a server that never ends its list
            assert [t.name for t in await all_tools(c)] == ["a", "b"]

    anyio.run(go)


# Keys -----------------------------------------------------------------------------------


def test_a_server_that_needs_a_key(
    script: Path, tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    """Defect 14: a key could not reach the server, by header or by environment."""
    monkeypatch.setenv("DEMO_KEY", KEY)
    monkeypatch.setenv("DEMO_AUTH", f"Bearer {KEY}")
    out, truth, at = tmp_path / "draft.toml", tmp_path / "truth", port()
    stdio = ["--stdio", f"{sys.executable} {script} stdio {truth} need-key"]
    assert main(["init", *stdio, "--out", str(out)]) == 2
    assert main(["init", *stdio, "--pass-env", "DEMO_KEY", "--out", str(out)]) == 0
    with http_server(script, truth, at, "need-key"):
        http = ["--url", f"http://127.0.0.1:{at}/mcp"]
        assert main(["init", *http, "--out", str(out), "--force"]) == 2
        named = [*http, "--header", "Authorization=DEMO_AUTH"]
        assert main(["init", *named, "--out", str(out), "--force"]) == 0
        report = tmp_path / "report.md"
        config = tmp_path / "check.toml"
        config.write_text(
            '[[tool]]\nname = "pay_invoice"\narguments = { invoice_id = "x" }\n'
            f'[tool.probe]\nfile = "{truth}"\n'
        )
        code = main(["check", *named, "--config", str(config), "--report", str(report)])
        assert code in (0, 1, 3), capsys.readouterr().out
    assert "--header Authorization=DEMO_AUTH" in report.read_text()
    shown = capsys.readouterr()
    for text in (shown.out, shown.err, out.read_text(), report.read_text()):
        assert KEY not in text


def test_the_key_options_say_what_is_wrong() -> None:
    env = {"AUTH": "Bearer abc", "KEY": "k-123"}
    good = Target.read("http://h/mcp", None, ["Authorization=AUTH"], environ=env)
    assert good.headers == {"Authorization": "Bearer abc"}
    assert good.secrets() == {"Bearer abc", "abc"}
    assert "abc" not in repr(good)
    assert Target.read(None, "prog --x", pass_env=["KEY"], environ=env).env == {"KEY": "k-123"}
    for url, stdio, headers, names, text in (
        ("http://h", None, ["Authorization=NOPE"], [], "NOPE is not set"),
        ("http://h", None, ["Authorization"], [], "NAME=VARIABLE"),
        ("http://h", None, [], ["KEY"], "--pass-env needs a command"),
        (None, "prog", ["A=AUTH"], [], "--header needs an address"),
        (None, "  ", [], [], "the command is empty"),
    ):
        with pytest.raises(TargetError, match=text):
            Target.read(url, stdio, headers, names, env)
    with pytest.raises(TargetError) as mistake:
        Target.read("http://h", None, ["Authorization=Bearer sk-live-1"], environ=env)
    assert "sk-live" not in str(mistake.value)


# The usual first mistakes ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "where", "text"),
    [
        ("", ["--upstream-url", "http://127.0.0.1:9/mcp"], "the server cannot be reached"),
        ("", ["--upstream-stdio", "no-such-program"], "the server cannot be reached"),
        (None, ["--upstream-url", "http://127.0.0.1:9/mcp"], "cannot read"),
        ('mode = "enforce', ["--upstream-url", "http://127.0.0.1:9/mcp"], "invalid config"),
        ('[tool.pay]\noffers = "lookup"', ["--upstream-url", "http://127.0.0.1:9/mcp"],
         "offers must be keys, read_back or neither"),
        ('store = "/no/such/folder/x.db"', ["--upstream-url", "http://127.0.0.1:9/mcp"],
         "cannot open the store"),
    ],
)  # fmt: skip
def test_a_first_mistake_ends_with_one_line(
    config: str | None, where: list[str], text: str, tmp_path: Path, capfd: Any
) -> None:
    path = tmp_path / "proxy.toml"
    if config is not None:
        path.write_text(config)
    assert main(["proxy", "--config", str(path), *where]) == 2
    err = capfd.readouterr().err
    assert text in err and len(err.strip().splitlines()) == 1, err
