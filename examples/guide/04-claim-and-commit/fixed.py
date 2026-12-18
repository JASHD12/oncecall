"""Pattern 4, fixed: claim the key with a lease, do the work, commit the result."""

import time

from mcp.server import MCPServer

server = MCPServer("guide-04-fixed")
LEASE_S = 30.0
claims: dict[str, dict] = {}  # key -> {"until": lease end} or {"result": first answer}
shipments: list[dict[str, str]] = []


@server.tool(description="Ship an order. A retry with the same key gets the first answer.")
def ship_order(order_id: str, idempotency_key: str | None = None) -> dict:
    key = idempotency_key or f"order:{order_id}"
    claim = claims.get(key)
    if claim and "result" in claim:
        return claim["result"]  # committed: answer again, do nothing
    if claim and claim["until"] > time.monotonic():
        return {"status": "in_progress", "retry_after_s": 1}  # someone holds the lease
    claims[key] = {"until": time.monotonic() + LEASE_S}  # claim (a conditional insert)
    shipment = {"id": f"shp-{len(shipments) + 1}", "order_id": order_id}
    shipments.append(shipment)
    claims[key] = {"result": shipment}  # commit the result with the effect
    return shipment


@server.tool(description="Shipments of an order (read only).")
def shipments_of(order_id: str) -> list[str]:
    return [s["id"] for s in shipments if s["order_id"] == order_id]


if __name__ == "__main__":
    server.run("stdio")
