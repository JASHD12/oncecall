"""Adapter "plain": a hand-written tool loop on the Messages API over MCP.

Runs in its own throwaway environment (bench/bench.toml lists the packages). It
reads one episode spec (JSON) from argv[1]:

    server_cmd   command that starts the MCP server (the benchmark, or the proxy)
    instruction  the task's instruction, sent as the user message
    system       the condition's system prompt
    model, base_url, max_turns, max_tokens, effort
    out          where to write the transcript and token usage

The loop is the benchmark's own (model_agent.py): the model sees every tool result,
including injected errors, and decides whether to retry. Every tool except
``finish`` is offered; the adapter calls ``finish`` itself when the model stops, so
the benchmark writes its result file. The API key is read from ANTHROPIC_API_KEY by
the SDK and removed from the MCP server's environment; in a dry run it is a
placeholder that only reaches the local stub.
"""

import json
import os
import sys

import anthropic
import anyio
from mcp import Client, StdioServerParameters


def _blocks(content) -> list:
    out = []
    for b in content:
        if b.type == "text":
            out.append({"type": "text", "text": b.text})
        elif b.type == "tool_use":
            out.append({"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)})
        else:
            out.append({"type": b.type})
    return out


async def episode(spec: dict) -> dict:
    client = anthropic.Anthropic(base_url=spec["base_url"], max_retries=2)
    cmd = spec["server_cmd"]
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    server = StdioServerParameters(command=cmd[0], args=cmd[1:], env=env)
    record: dict = {"turns": [], "usage": [], "stop": None}
    async with Client(server, mode="legacy") as mcp:
        listed = await mcp.list_tools()
        tools = [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in listed.tools
            if t.name != "finish"
        ]
        messages: list = [{"role": "user", "content": spec["instruction"]}]
        for _ in range(spec["max_turns"]):
            open(
                os.path.join(os.path.dirname(spec["out"]) or ".", "model_called"), "w"
            ).close()  # runner: the model acted
            resp = client.messages.create(
                model=spec["model"],
                max_tokens=spec["max_tokens"],
                system=spec["system"],
                tools=tools,
                messages=messages,
                output_config={"effort": spec["effort"]},
            )
            u = resp.usage
            record["usage"].append(
                {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens}
            )
            record["turns"].append({"role": "assistant", "content": _blocks(resp.content)})
            record["stop"] = resp.stop_reason
            if resp.stop_reason in ("refusal", "max_tokens"):
                break
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                break
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for tu in uses:
                r = await mcp.call_tool(tu.name, dict(tu.input))
                text = "\n".join(getattr(c, "text", "") for c in r.content)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tu.id,
                        "content": text,
                        "is_error": bool(r.is_error),
                    }
                )
            record["turns"].append({"role": "user", "content": results})
            messages.append({"role": "user", "content": results})
        else:
            record["stop"] = "max_turns"
        await mcp.call_tool("finish", {"summary": f"adapter stop: {record['stop']}"})
    return record


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        spec = json.load(f)
    record = anyio.run(episode, spec)
    with open(spec["out"], "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)


if __name__ == "__main__":
    main()
