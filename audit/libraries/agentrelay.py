"""agentrelay 0.1.2 (MIT): `@tool(runtime, name=...)` inside `runtime.agent_session(...)`.

README (PyPI, read 2026-12-16): the key is a hash of tool name, phase and arguments, and
"a unique index at the DB layer enforces 'do not run the same tool call twice for a
given run'". Each `agent_session` gets a new run id (source, runtime.py), so a retry in a
new process is a new run; the library documents no way to continue a run except replay.
The adapter follows the Quickstart: one session per call, SQLite via AGENTTRAIL_DB_URL.
Records do not expire.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, ClassVar

from oncecall.harness.tool import Tool, unreachable


class AgentRelay:
    name = "agentrelay 0.1.2"
    settings: ClassVar[dict[str, str]] = {
        "default": "Quickstart: one agent_session per call, SQLite file"
    }

    def tool_mode(self, setting: str) -> str:
        return "no_keys"

    def call(self, tool: Tool, workdir: Path, setting: str, key: str, args: dict[str, Any],
             store_down: bool) -> Any:  # fmt: skip
        db = str(unreachable(workdir, "agenttrail.db") if store_down else workdir / "agenttrail.db")
        os.environ["AGENTTRAIL_DB_URL"] = f"sqlite:///{db}"
        from agent_relay.runtime import AgentRuntime
        from agent_relay.tooling import tool as relay_tool

        runtime = AgentRuntime.from_env()

        @relay_tool(runtime, name="pay_invoice")
        def pay_invoice(invoice_id: str, amount_cents: int) -> Any:
            return tool.pay(invoice_id, amount_cents)

        with runtime.agent_session(name="pay", input_payload=args) as session:
            result = pay_invoice(**args)
            session.set_output(result)
        return result

    def takeover_wait(self, setting: str) -> float:
        return 1.0

    def expire(self, workdir: Path, setting: str) -> None:
        return None


ADAPTER = AgentRelay()
