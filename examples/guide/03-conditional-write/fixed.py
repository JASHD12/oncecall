"""Pattern 3, fixed: the write applies only if the state is still what the client saw."""

from mcp.server import MCPServer

server = MCPServer("guide-03-fixed")
balances: dict[str, int] = {}


@server.tool(description="Add credit if the balance still equals expected_balance.")
def add_credit(account: str, amount: int, expected_balance: int) -> dict:
    current = balances.get(account, 0)
    if current != expected_balance:  # compare and set: a retry finds the new balance
        return {"account": account, "balance": current, "applied": False}
    balances[account] = current + amount
    return {"account": account, "balance": balances[account], "applied": True}


@server.tool(description="The balance of an account (read only).")
def balance(account: str) -> int:
    return balances.get(account, 0)


if __name__ == "__main__":
    server.run("stdio")
