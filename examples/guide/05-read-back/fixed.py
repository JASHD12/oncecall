"""Pattern 5, fixed: a read tool finds payments by the client's reference."""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

server = MCPServer("guide-05-fixed")
payments: list[dict[str, object]] = []


@server.tool(description="Pay a supplier. Find it again with find_payments(reference).")
def pay_supplier(reference: str, amount_cents: int) -> dict:
    payment = {"id": f"pay-{len(payments) + 1}", "reference": reference, "amount": amount_cents}
    payments.append(payment)
    return payment


@server.tool(
    annotations=ToolAnnotations(read_only_hint=True),
    description="Payments made with a reference: read this before retrying pay_supplier.",
)
def find_payments(reference: str) -> list[str]:
    return [str(p["id"]) for p in payments if p["reference"] == reference]


if __name__ == "__main__":
    server.run("stdio")
