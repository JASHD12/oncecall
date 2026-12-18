"""mycelium-runtime 1.38.8 (MIT): `@ledger_sync(storage=..., transition_binding=...)`.

README (PyPI, read 2026-12-16), "Quickstart: idempotency & audit receipts" and
"Resolution gates": the call's identity is its `tool_call_id`; a duplicate of an
in-flight call polls; a completed call returns the stored result; an ambiguous
mutating transition is hard-blocked ("never blind re-execute a side effect"). The tool
has no provider key, so it is bound as `non_idempotent_mutate`. Storage: the SQLite
ledger. Default lease 3600 s; the second setting uses a 2 s lease so that the
take-over path is reached within the run. No CLI setup or `skills install` was run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from mycelium import ledger_sync
from mycelium.storage.sqlite_ledger import SqliteLedgerStorage
from mycelium.transition import SideEffectClass, ToolTransitionBinding

from oncecall.harness.tool import Tool, unreachable

SHORT_LEASE = 2.0


class Mycelium:
    name = "mycelium-runtime 1.38.8"
    settings: ClassVar[dict[str, str]] = {
        "default": "SQLite ledger, non_idempotent_mutate, lease 3600 s",
        "short_lease": "as default, lease_ttl=2 s (take-over reached in the run)",
    }

    def tool_mode(self, setting: str) -> str:
        return "no_keys"

    def call(self, tool: Tool, workdir: Path, setting: str, key: str, args: dict[str, Any],
             store_down: bool) -> Any:  # fmt: skip
        path = unreachable(workdir, "ledger.db") if store_down else workdir / "ledger.db"
        binding = ToolTransitionBinding.for_tool(
            agent_id="harness",
            policy_version="1",
            side_effect_class=SideEffectClass.NON_IDEMPOTENT_MUTATE,
        )
        extra: dict[str, Any] = {"lease_ttl": SHORT_LEASE} if setting == "short_lease" else {}

        @ledger_sync(storage=SqliteLedgerStorage(path), transition_binding=binding, **extra)
        def pay_invoice(invoice_id: str, amount_cents: int) -> Any:
            return tool.pay(invoice_id, amount_cents)

        return pay_invoice(**args, tool_call_id=f"pay:{key}")

    def takeover_wait(self, setting: str) -> float:
        return SHORT_LEASE + 1 if setting == "short_lease" else 1.0

    def expire(self, workdir: Path, setting: str) -> None:
        return None  # the ledger keeps entries; no expiry is configured


ADAPTER = Mycelium()
