"""Pattern 1, failing: the tool takes an idempotency key but does not keep it."""

from mcp.server import MCPServer

server = MCPServer("guide-01-failing")
payments: list[dict[str, object]] = []


@server.tool(description="Pay an invoice.")
def pay_invoice(invoice_id: str, amount_cents: int, idempotency_key: str | None = None) -> dict:
    payment = {"id": f"pay-{len(payments) + 1}", "invoice_id": invoice_id, "amount": amount_cents}
    payments.append(payment)  # the key is accepted and ignored: a retry pays again
    return payment


@server.tool(description="Payments of an invoice (read only).")
def payments_of(invoice_id: str) -> list[str]:
    return [str(p["id"]) for p in payments if p["invoice_id"] == invoice_id]


if __name__ == "__main__":
    server.run("stdio")
