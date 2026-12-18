"""IdempotencyBench adapter: the OpenAI Agents SDK over MCP (stdio).

    pip install -e '.[mcp]' -r adapters/requirements/openai-agents.txt
    python adapters/openai_agents.py --task payments-74f7376314 --out runs/oa.json \
        --model claude-haiku-5-5

The model is reached through Anthropic's OpenAI-compatible Chat Completions endpoint
(``--base-url`` + ``/v1/``), which ignores the effort setting. Tracing is off, so no
request goes to OpenAI. The MCP session timeout is 30 s so that a slow first start of
the server is not counted as a failure. ``finish`` is hidden from the model; the
adapter calls it. The API key is removed from the MCP server's environment.
"""

import os

import _common
import anyio
from agents import (
    Agent,
    MaxTurnsExceeded,
    ModelSettings,
    OpenAIChatCompletionsModel,
    Runner,
    set_tracing_disabled,
)
from agents.mcp import MCPServerStdio, create_static_tool_filter
from openai import AsyncOpenAI

set_tracing_disabled(True)


async def episode(spec: dict) -> dict:
    record: dict = {"turns": [], "usage": [], "stop": None}
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    cmd = spec["server_cmd"]
    client = AsyncOpenAI(base_url=spec["base_url"].rstrip("/") + "/v1/",
                         api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=2)  # fmt: skip
    model = OpenAIChatCompletionsModel(model=spec["model"], openai_client=client)
    params = {"command": cmd[0], "args": cmd[1:], "env": env}
    hide = create_static_tool_filter(blocked_tool_names=["finish"])  # the adapter calls it
    async with MCPServerStdio(
        params=params, client_session_timeout_seconds=30, tool_filter=hide
    ) as server:
        listed = await server.list_tools()
        agent = Agent(
            name="subject",
            instructions=spec["system"],
            model=model,
            model_settings=ModelSettings(max_tokens=spec["max_tokens"]),
            mcp_servers=[server],
        )
        try:
            result = await Runner.run(agent, spec["instruction"], max_turns=spec["max_turns"])
            record["stop"] = "end_turn"
            items = result.new_items
            usage = result.context_wrapper.usage
        except MaxTurnsExceeded as exc:
            record["stop"] = "max_turns"
            items = exc.run_data.new_items if exc.run_data else []
            usage = exc.run_data.context_wrapper.usage if exc.run_data else None
        if usage is not None:
            record["usage"].append({"input_tokens": usage.input_tokens,
                                    "output_tokens": usage.output_tokens})  # fmt: skip
        for item in items:
            record["turns"].append({"type": item.type, "raw": str(item.raw_item)[:2000]})
        record["tools"] = [t.name for t in listed]
        await server.call_tool("finish", {"summary": f"adapter stop: {record['stop']}"})
    return record


def main() -> None:
    spec = _common.spec_from_args(__doc__.splitlines()[0])
    _common.finish(spec, anyio.run(episode, spec))


if __name__ == "__main__":
    main()
