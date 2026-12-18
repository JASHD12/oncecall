"""Pattern 2, fixed: the client's reference is a natural key; a repeat is an upsert."""

from mcp.server import MCPServer

server = MCPServer("guide-02-fixed")
orders: dict[str, dict[str, str]] = {}  # order_ref -> order (a unique index in a database)


@server.tool(description="Place an order; the same order_ref always means the same order.")
def place_order(order_ref: str, item: str) -> dict:
    if order_ref not in orders:
        orders[order_ref] = {"id": f"ord-{len(orders) + 1}", "order_ref": order_ref, "item": item}
    return orders[order_ref]


@server.tool(description="Orders with a reference (read only).")
def orders_with(order_ref: str) -> list[str]:
    return [o["id"] for o in orders.values() if o["order_ref"] == order_ref]


if __name__ == "__main__":
    server.run("stdio")
