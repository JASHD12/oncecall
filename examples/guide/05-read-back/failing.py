"""Pattern 5, failing: after a lost answer nobody can find out whether the payment exists."""

from mcp.server import MCPServer

server = MCPServer("guide-05-failing")
payments: list[dict[str, object]] = []


@server.tool(description="Pay a supplier.")
def pay_supplier(reference: str, amount_cents: int) -> dict:
    payment = {"id": f"pay-{len(payments) + 1}", "reference": reference, "amount": amount_cents}
    payments.append(payment)
    return payment  # no read tool: a client cannot read back before it retries


if __name__ == "__main__":
    server.run("stdio")
