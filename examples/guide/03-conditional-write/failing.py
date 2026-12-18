"""Pattern 3, failing: the expected balance is accepted but never compared."""

from mcp.server import MCPServer

server = MCPServer("guide-03-failing")
balances: dict[str, int] = {}


@server.tool(description="Add credit to an account that has the expected balance.")
def add_credit(account: str, amount: int, expected_balance: int) -> dict:
    balances[account] = balances.get(account, 0) + amount  # a retry adds it again
    return {"account": account, "balance": balances[account]}


@server.tool(description="The balance of an account (read only).")
def balance(account: str) -> int:
    return balances.get(account, 0)


if __name__ == "__main__":
    server.run("stdio")
