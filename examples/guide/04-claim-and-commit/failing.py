"""Pattern 4, failing: a lock per key during the work, released afterwards, no result."""

import threading

from mcp.server import MCPServer

server = MCPServer("guide-04-failing")
locks: dict[str, threading.Lock] = {}
shipments: list[dict[str, str]] = []


@server.tool(description="Ship an order (one at a time per key).")
def ship_order(order_id: str, idempotency_key: str | None = None) -> dict:
    lock = locks.setdefault(idempotency_key or order_id, threading.Lock())
    with lock:  # stops two calls at once, but not a retry after the first finished
        shipment = {"id": f"shp-{len(shipments) + 1}", "order_id": order_id}
        shipments.append(shipment)
    return shipment


@server.tool(description="Shipments of an order (read only).")
def shipments_of(order_id: str) -> list[str]:
    return [s["id"] for s in shipments if s["order_id"] == order_id]


if __name__ == "__main__":
    server.run("stdio")
