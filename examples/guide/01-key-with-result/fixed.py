"""Pattern 1, fixed: the key is stored with the result, in the same step as the effect."""

from mcp.server import MCPServer

server = MCPServer("guide-01-fixed")
payments: list[dict[str, object]] = []
results: dict[str, dict[str, object]] = {}  # idempotency key -> the first answer


@server.tool(description="Pay an invoice. A retry with the same key returns the first answer.")
def pay_invoice(invoice_id: str, amount_cents: int, idempotency_key: str | None = None) -> dict:
    if idempotency_key is not None and idempotency_key in results:
        return results[idempotency_key]  # a real service checks the arguments match, too
    payment = {"id": f"pay-{len(payments) + 1}", "invoice_id": invoice_id, "amount": amount_cents}
    payments.append(payment)
    if idempotency_key is not None:
        results[idempotency_key] = payment  # in a database: one transaction with the effect
    return payment


@server.tool(description="Payments of an invoice (read only).")
def payments_of(invoice_id: str) -> list[str]:
    return [str(p["id"]) for p in payments if p["invoice_id"] == invoice_id]


if __name__ == "__main__":
    server.run("stdio")
