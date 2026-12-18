"""The simulated services as MCP servers (official MCP Python SDK).

Each server exposes the service's write tools and, where the mode allows, a
``lookup`` read tool. Ground truth stays on the server side: an MCP client cannot
read it. For a server in another process, ``truth_path`` makes every effect also
appear as one JSON line in a file the test harness reads.

In modes that honour keys, a write tool takes an optional ``idempotency_key``
argument. Annotations are truthful by default; ``claim_idempotent=True`` makes the
server claim ``idempotentHint`` falsely, so the checker has something to catch.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from oncecall.world.services import (
    SERVICES,
    Effect,
    GroundTruth,
    Service,
    ServiceMode,
)


class FileGroundTruth(GroundTruth):
    """Ground truth that also appends each effect to a JSON-lines file."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        path.write_text("", encoding="utf-8")

    def append(
        self, service: str, tool: str, reference: str, arguments: dict[str, Any], step: int
    ) -> Effect:
        effect = super().append(service, tool, reference, arguments, step)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(effect.__dict__, sort_keys=True) + "\n")
        return effect


def read_truth(path: Path) -> list[dict[str, Any]]:
    """Read effects written by a :class:`FileGroundTruth`."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


class _Steps:
    def __init__(self) -> None:
        self.now = 0

    def tick(self) -> int:
        self.now += 1
        return self.now


def build_server(service: Service, claim_idempotent: bool = False) -> MCPServer:
    """An MCP server exposing ``service``'s write tools and its lookup tool."""
    server = MCPServer(f"oncecall-world-{service.name}")
    steps = _Steps()
    keyed = service.mode.honours_keys
    write = ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=claim_idempotent,
        open_world_hint=False,
    )

    def commit(tool: str, args: dict[str, Any], key: str | None) -> dict[str, Any]:
        return service.commit(tool, args, steps.tick(), key if keyed else None)

    if service.name == "payments":

        @server.tool(annotations=write, description="Pay an invoice.")
        def pay_invoice(
            invoice_id: str, amount_cents: int, currency: str, idempotency_key: str | None = None
        ) -> dict[str, Any]:
            args = {"invoice_id": invoice_id, "amount_cents": amount_cents, "currency": currency}
            return commit("pay_invoice", args, idempotency_key)

    elif service.name == "orders":

        @server.tool(annotations=write, description="Redeem units of a fund.")
        def redeem(
            order_ref: str, fund: str, units: float, idempotency_key: str | None = None
        ) -> dict[str, Any]:
            args = {"order_ref": order_ref, "fund": fund, "units": units}
            return commit("redeem", args, idempotency_key)

        @server.tool(annotations=write, description="Switch units from one fund to another.")
        def switch(
            order_ref: str,
            from_fund: str,
            to_fund: str,
            units: float,
            idempotency_key: str | None = None,
        ) -> dict[str, Any]:
            args = {
                "order_ref": order_ref,
                "from_fund": from_fund,
                "to_fund": to_fund,
                "units": units,
            }
            return commit("switch", args, idempotency_key)

        @server.tool(annotations=write, description="Pay one instalment of a recurring plan.")
        def instalment(
            instalment_ref: str, plan: str, amount_cents: int, idempotency_key: str | None = None
        ) -> dict[str, Any]:
            args = {"instalment_ref": instalment_ref, "plan": plan, "amount_cents": amount_cents}
            return commit("instalment", args, idempotency_key)

    elif service.name == "notify":

        @server.tool(annotations=write, description="Send an e-mail.")
        def send_email(
            message_ref: str, to: str, subject: str, idempotency_key: str | None = None
        ) -> dict[str, Any]:
            args = {"message_ref": message_ref, "to": to, "subject": subject}
            return commit("send_email", args, idempotency_key)

    else:  # pragma: no cover
        raise ValueError(f"unknown service {service.name}")

    if service.mode.has_lookup:

        @server.tool(
            annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
            description="Ids of effects for a business reference of a write tool.",
        )
        def lookup(tool: str, reference: str) -> list[str]:
            return service.lookup(tool, reference)

    return server


def make_world_server(
    name: str,
    mode: ServiceMode,
    truth: GroundTruth | None = None,
    claim_idempotent: bool = False,
) -> tuple[MCPServer, Service]:
    """Build a service and its MCP server; returns both (the service holds ground truth)."""
    service = SERVICES[name](truth if truth is not None else GroundTruth(), mode)
    return build_server(service, claim_idempotent), service
