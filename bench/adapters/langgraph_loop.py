"""Adapter "langgraph": a LangGraph graph (model node and ToolNode) over MCP tools.

Same episode spec as plain_loop.py. The model is LangChain's ChatAnthropic pointed
at ``base_url``; the MCP tools come from ``langchain.mcp`` (FastMCP client over
stdio). No retry policy is set: LangGraph's default, so every repeat is the model's.
The model may make at most ``max_turns`` requests. The API key is removed from the
environment of the MCP server and everything it starts.
"""

import json
import os
import sys
import warnings

import anyio
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

warnings.filterwarnings("ignore")  # LangChainBetaWarning on import

from fastmcp import Client  # noqa: E402
from fastmcp.client.transports import StdioTransport  # noqa: E402
from langchain.mcp import MCPAdapter  # noqa: E402


async def episode(spec: dict) -> dict:
    record: dict = {"turns": [], "usage": [], "stop": None}
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    cmd = spec["server_cmd"]
    client = Client(StdioTransport(command=cmd[0], args=cmd[1:], env=env))
    model = ChatAnthropic(model=spec["model"], base_url=spec["base_url"],
                          max_tokens=spec["max_tokens"], effort=spec["effort"],
                          max_retries=2)  # fmt: skip
    async with MCPAdapter(client) as adapter:
        tools = await adapter.list_tools()
        finish = next(t for t in tools if t.name == "finish")
        work = [t for t in tools if t.name != "finish"]
        bound = model.bind_tools(work)
        calls = {"n": 0}

        async def agent(state: MessagesState) -> dict:
            calls["n"] += 1
            open(
                os.path.join(os.path.dirname(spec["out"]) or ".", "model_called"), "w"
            ).close()  # runner: the model acted
            msg = await bound.ainvoke(state["messages"])
            u = msg.usage_metadata or {}
            record["usage"].append({"input_tokens": u.get("input_tokens", 0),
                                    "output_tokens": u.get("output_tokens", 0)})  # fmt: skip
            record["stop"] = msg.response_metadata.get("stop_reason")
            record["turns"].append({"role": "assistant", "content": msg.content,
                                    "tool_calls": msg.tool_calls})  # fmt: skip
            return {"messages": [msg]}

        def route(state: MessagesState) -> str:
            last = state["messages"][-1]
            if record["stop"] in ("refusal", "max_tokens"):
                return END
            if isinstance(last, AIMessage) and last.tool_calls:
                if calls["n"] >= spec["max_turns"]:
                    record["stop"] = "max_turns"
                    return END
                return "tools"
            return END

        g = StateGraph(MessagesState)
        g.add_node("agent", agent)
        g.add_node("tools", ToolNode(work))
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", route, ["tools", END])
        g.add_edge("tools", "agent")
        start = [SystemMessage(spec["system"]), HumanMessage(spec["instruction"])]
        out = await g.compile().ainvoke({"messages": start},
                                        {"recursion_limit": 4 * spec["max_turns"] + 4})  # fmt: skip
        for m in out["messages"]:
            if isinstance(m, ToolMessage):
                record["turns"].append({"role": "tool", "content": str(m.content)[:2000],
                                        "status": m.status})  # fmt: skip
        await finish.ainvoke({"summary": f"adapter stop: {record['stop']}"})
    return record


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        spec = json.load(f)
    record = anyio.run(episode, spec)
    with open(spec["out"], "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1, default=str)


if __name__ == "__main__":
    main()
