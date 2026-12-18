"""Pattern 6, failing: the tool says it is idempotent, and a retry repeats it."""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

server = MCPServer("guide-06-failing")
tickets: list[dict[str, str]] = []


@server.tool(
    annotations=ToolAnnotations(read_only_hint=False, idempotent_hint=True),  # not true
    description="Open a support ticket.",
)
def open_ticket(subject: str) -> dict:
    ticket = {"id": f"t-{len(tickets) + 1}", "subject": subject}
    tickets.append(ticket)
    return ticket


@server.tool(annotations=ToolAnnotations(read_only_hint=True), description="Tickets by subject.")
def tickets_about(subject: str) -> list[str]:
    return [t["id"] for t in tickets if t["subject"] == subject]


if __name__ == "__main__":
    server.run("stdio")
