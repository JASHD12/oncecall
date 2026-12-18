"""Pattern 2, failing: every call inserts a new order, even for the same reference."""

from mcp.server import MCPServer

server = MCPServer("guide-02-failing")
orders: list[dict[str, str]] = []


@server.tool(description="Place an order for the client's order reference.")
def place_order(order_ref: str, item: str) -> dict:
    order = {"id": f"ord-{len(orders) + 1}", "order_ref": order_ref, "item": item}
    orders.append(order)
    return order


@server.tool(description="Orders with a reference (read only).")
def orders_with(order_ref: str) -> list[str]:
    return [o["id"] for o in orders if o["order_ref"] == order_ref]


if __name__ == "__main__":
    server.run("stdio")
