"""Pattern 7, fixed: a client-chosen reminder_id makes the retry safe, and the hint says so."""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

server = MCPServer("guide-07-fixed")
sent: dict[str, dict[str, str]] = {}  # reminder_id -> message


@server.tool(
    annotations=ToolAnnotations(read_only_hint=False, idempotent_hint=True),  # true here
    description="Send a reminder. Safe to retry with the same reminder_id.",
)
def send_reminder(reminder_id: str, to: str, text: str) -> dict:
    if reminder_id not in sent:
        sent[reminder_id] = {"id": f"m-{len(sent) + 1}", "to": to, "text": text}
    return sent[reminder_id]


@server.tool(annotations=ToolAnnotations(read_only_hint=True), description="Reminders sent.")
def sent_to(to: str) -> list[str]:
    return [m["id"] for m in sent.values() if m["to"] == to]


if __name__ == "__main__":
    server.run("stdio")
