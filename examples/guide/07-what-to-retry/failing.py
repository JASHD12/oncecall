"""Pattern 7, failing: nothing tells a client whether a retry is safe, and it is not."""

from mcp.server import MCPServer

server = MCPServer("guide-07-failing")
sent: list[dict[str, str]] = []


@server.tool(description="Send a reminder.")
def send_reminder(to: str, text: str) -> dict:
    message = {"id": f"m-{len(sent) + 1}", "to": to, "text": text}
    sent.append(message)  # a client that retries every error sends it twice
    return message


@server.tool(description="Reminders sent to someone (read only).")
def sent_to(to: str) -> list[str]:
    return [m["id"] for m in sent if m["to"] == to]


if __name__ == "__main__":
    server.run("stdio")
