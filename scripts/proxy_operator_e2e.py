"""End to end, with real processes: a bank pays and then answers with an error, the proxy
holds the call, a person lists and releases it with the printed command, and the next
call gets the result without a second payment. The same for a call that needs an approval.

    python scripts/proxy_operator_e2e.py STORE      # a SQLite path or postgresql://...
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

import anyio
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

ONCECALL = [str(Path(sys.executable).with_name("oncecall"))]
BANK = """
import sys
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("bank")


@server.tool()
def pay_invoice(invoice_id: str) -> str:
    with open(sys.argv[1], "a") as book:
        book.write(invoice_id + "\\n")
    raise ToolError("the request timed out")


@server.tool()
def close_account(account: str) -> str:
    with open(sys.argv[1], "a") as book:
        book.write(account + "\\n")
    return "closed"


server.run()
"""
CONFIG = """
store = "{store}"
tenant = "{run}"
retention_days = 30
[tool.pay_invoice]
offers = "neither"
business_key = ["invoice_id"]
[tool.close_account]
offers = "neither"
irreversible = true
"""


def operator(printed: str) -> str:
    """Run a command as the refusal printed it."""
    words = printed.replace("NAME", "ana").split()
    assert words[0] == "oncecall", printed
    done = subprocess.run([*ONCECALL, *words[1:]], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout


def main(store: str) -> None:
    run = uuid.uuid4().hex[:8]
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        book, config, bank = home / "book.txt", home / "proxy.toml", home / "bank.py"
        bank.write_text(BANK)
        config.write_text(CONFIG.format(store=store, run=run))

        async def call(tool: str, **arguments: Any) -> tuple[str, list[str]]:
            """One call through a new proxy process: (status, commands it printed)."""
            args = ["proxy", "--config", str(config), "--upstream-stdio"]
            words = [*ONCECALL, *args, f"{sys.executable} {bank} {book}"]
            server = StdioServerParameters(command=words[0], args=words[1:])
            async with Client(stdio_client(server)) as client:
                result = await client.call_tool(tool, arguments)
            text = " ".join(getattr(c, "text", "") for c in result.content)
            printed = [c for c in re.findall(r"`([^`]+)`", text) if c.startswith("oncecall ")]
            return str((result.meta or {}).get("oncecall/status")), printed

        def pending() -> list[dict[str, Any]]:
            lines = operator(f"oncecall pending --config {config}").splitlines()
            return [item for ln in lines if run in json.dumps(item := json.loads(ln))]

        invoice, account = f"inv-{run}", f"acc-{run}"
        status, commands = anyio.run(lambda: call("pay_invoice", invoice_id=invoice))
        assert status == "held", status
        (item,) = pending()
        assert item["tool"] == "pay_invoice" and "timed out" in item["reason"], item
        print("held and listed:", item["tool"], item["arguments"])
        print(operator(commands[0]).strip())
        status, _ = anyio.run(lambda: call("pay_invoice", invoice_id=invoice))
        assert status == "replayed" and book.read_text().split() == [invoice], status

        status, commands = anyio.run(lambda: call("close_account", account=account))
        assert status == "approval_needed" and pending()[0]["waits_for"] == "approval", status
        print(operator(commands[0]).strip())
        status, _ = anyio.run(lambda: call("close_account", account=account))
        assert status == "executed" and book.read_text().split() == [invoice, account], status
        assert pending() == []


if __name__ == "__main__":
    main(sys.argv[1])
