"""Driver: LangGraph with tools from `langchain.mcp` (the successor of the archived
langchain-mcp-adapters; FastMCP client underneath)."""

import json
import sys
import warnings

import anyio
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import RetryPolicy

warnings.filterwarnings("ignore")  # LangChainBetaWarning on import

from fastmcp import Client  # noqa: E402
from langchain.mcp import MCPAdapter  # noqa: E402

ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}
TURNS = {"n": 0}


def agent(state: MessagesState) -> dict:
    """Turn 1: call pay_invoice once. Turn 2: stop, whatever the tool returned."""
    TURNS["n"] += 1
    if not any(isinstance(m, ToolMessage) for m in state["messages"]):
        call = {"name": "pay_invoice", "args": ARGS, "id": "call-1", "type": "tool_call"}
        return {"messages": [AIMessage(content="", tool_calls=[call])]}
    return {"messages": [AIMessage(content="done")]}


def route(state: MessagesState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END


def tools_node(tools: list, opt: dict):
    """The ToolNode; with `raise_after_return` (round 2, fault `error_after_return`), the
    node raises ConnectionError once after the tool returned, as a later step would."""
    node = ToolNode(tools)
    if not opt.get("raise_after_return"):
        return node
    raised = {"n": 0}

    async def run(state: MessagesState, config: RunnableConfig) -> dict:
        out = await node.ainvoke(state, config)
        if raised["n"] == 0:
            raised["n"] += 1
            raise ConnectionError("injected by the driver after the tool returned")
        return out

    return run


async def main(url: str, opt: dict) -> dict:
    # The docs: MCPAdapter's own client times out after 300 s; to change it, pass a
    # FastMCP client with `timeout` set.
    target = Client(url, timeout=opt["timeout"]) if "timeout" in opt else url
    async with MCPAdapter(target) as adapter:
        tools = await adapter.list_tools()
        g = StateGraph(MessagesState)
        g.add_node("agent", agent)
        retry = opt.get("retry_policy")
        policy = RetryPolicy(initial_interval=0.1, jitter=False) if retry else None
        g.add_node("tools", tools_node(tools, opt), retry_policy=policy)
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", route, ["tools", END])
        g.add_edge("tools", "agent")
        out = await g.compile().ainvoke({"messages": [("user", "pay invoice inv-1")]})
    seen = [str(m.content)[:200] for m in out["messages"] if isinstance(m, ToolMessage)]
    return {"outcome": "completed", "seen": " | ".join(seen)[:200], "model_turns": TURNS["n"]}


def run() -> None:
    url, opt = sys.argv[1], json.loads(sys.argv[2])
    try:
        res = anyio.run(main, url, opt)
    except BaseException as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        res = {"outcome": "raised", "seen": f"{type(exc).__name__}: {exc}"[:200]}
    from importlib.metadata import version

    res["mcp_version"] = version("mcp")
    print("RESULT " + json.dumps(res))


run()
