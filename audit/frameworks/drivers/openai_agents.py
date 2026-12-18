"""Driver: OpenAI Agents SDK with a scripted model and an MCP server over HTTP."""

import json
import sys

import anyio
from agents import Agent, Runner, set_tracing_disabled
from agents.items import ModelResponse
from agents.mcp import MCPServerStreamableHttp
from agents.models.interface import Model
from agents.usage import Usage
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)

set_tracing_disabled(True)
ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}
SEEN: list[str] = []


class ScriptedModel(Model):
    """Turn 1: call pay_invoice once. Turn 2: stop, whatever the tool returned."""

    def __init__(self) -> None:
        self.turns = 0

    async def get_response(self, system_instructions, input, *args, **kwargs):  # type: ignore[no-untyped-def]
        self.turns += 1
        if self.turns == 1:
            item = ResponseFunctionToolCall(
                type="function_call",
                call_id="call-1",
                name="pay_invoice",
                arguments=json.dumps(ARGS),
                id="fc-1",
                status="completed",
            )
        else:
            if isinstance(input, list):
                SEEN.extend(
                    str(i.get("output", ""))[:200]
                    for i in input
                    if isinstance(i, dict) and i.get("type") == "function_call_output"
                )
            item = ResponseOutputMessage(
                type="message",
                id="msg-1",
                role="assistant",
                status="completed",
                content=[ResponseOutputText(type="output_text", text="done", annotations=[])],
            )
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    def stream_response(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        raise NotImplementedError


async def main(url: str, opt: dict) -> dict:
    model = ScriptedModel()
    async with MCPServerStreamableHttp(params={"url": url}, **opt) as server:
        agent = Agent(name="payer", instructions="", model=model, mcp_servers=[server])
        await Runner.run(agent, "pay invoice inv-1")
    return {"outcome": "completed", "seen": " | ".join(SEEN)[:200], "model_turns": model.turns}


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
