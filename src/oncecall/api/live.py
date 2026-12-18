"""The playground's live model: an open model through Hugging Face Inference Providers
(an OpenAI-compatible Chat Completions endpoint) as the agent, on the same simulated
world, fault and protection as the scripted agent (``oncecall.api.playground``).

Off unless ``ONCECALL_HF_TOKEN`` is set. The visitor picks only menu values; the
instruction is fixed. Caps: at most ``max_requests`` model requests and
``max_output_tokens`` output tokens each; a run stops before a request that could
pass ``ceiling_usd``; the app adds the daily cap (``create_app(daily_cap_usd=...)``).
Cost comes from the response's ``usage`` and the prices in docs/COSTS.md; a request
without ``usage``, or one that timed out, is counted at its worst case.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oncecall.api.playground import Choice, attempt, play
from oncecall.check.run import Call

ROUTER = "https://router.huggingface.co/v1"
#: docs/COSTS.md (T140): the playground's model and its prices, USD per million tokens.
DEFAULT_MODEL = "meta-llama/Llama-3.1-8B-Instruct:groq"
DEFAULT_PRICES = (0.05, 0.08)
#: Worst-case input tokens of one request, for the ceiling before a request.
WORST_INPUT = 1500

INSTRUCTION = (
    "You operate a simulated {service} service for a demo. Task: call the tool "
    "`{tool}` once with exactly these arguments: {arguments}. If a call fails, decide "
    "yourself whether to call again. When the task is done or you stop, answer DONE."
)

#: Sends a Chat Completions body, returns the response body; raises TimeoutError.
Transport = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class LiveSettings:
    model: str = DEFAULT_MODEL
    price_in: float = DEFAULT_PRICES[0]
    price_out: float = DEFAULT_PRICES[1]
    max_requests: int = 4
    max_output_tokens: int = 512
    ceiling_usd: float = 0.002
    timeout_seconds: float = 20.0

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.price_in + completion_tokens * self.price_out) / 1e6

    def worst_request(self) -> float:
        return self.cost(WORST_INPUT, self.max_output_tokens)


def http_transport(base_url: str, token: str, timeout: float) -> Transport:
    """POST to ``{base_url}/chat/completions`` with the token as a bearer header."""

    def send(body: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "oncecall-playground",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return dict(json.loads(resp.read()))
        except TimeoutError as exc:
            raise TimeoutError("the model did not answer in time") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise TimeoutError("the model did not answer in time") from exc
            raise

    return send


def _tool(call: Call) -> dict[str, Any]:
    props = {
        k: {"type": "number" if isinstance(v, int | float) else "string"}
        for k, v in call.arguments.items()
    }
    return {
        "type": "function",
        "function": {
            "name": call.tool,
            "description": f"{call.tool} on the simulated {call.service} service.",
            "parameters": {"type": "object", "properties": props, "required": list(props)},
        },
    }


def _same(args: Any, want: dict[str, Any]) -> bool:
    if not isinstance(args, dict) or set(args) != set(want):
        return False
    return all(str(args[k]) == str(v) or args[k] == v for k, v in want.items())


def instruction(call: Call) -> str:
    """The fixed instruction for a scenario's call (the visitor cannot change it)."""
    return INSTRUCTION.format(service=call.service, tool=call.tool,
                              arguments=json.dumps(call.arguments, sort_keys=True))  # fmt: skip


class LiveRun:
    """One live run: the model as an :data:`oncecall.api.playground.Agent`."""

    def __init__(self, settings: LiveSettings, transport: Transport) -> None:
        self.s, self.transport = settings, transport
        self.usd = 0.0
        self.turns: list[dict[str, Any]] = []
        self.stopped = ""

    def __call__(
        self, act: Callable[[], Any], call: Call, steps: list[dict[str, Any]], outcomes: list[str]
    ) -> None:
        messages: list[dict[str, Any]] = [{"role": "user", "content": instruction(call)}]
        sends = 0
        for n in range(1, self.s.max_requests + 1):
            if self.usd + self.s.worst_request() > self.s.ceiling_usd:
                self.stopped = "the run's cost ceiling would be passed"
                break
            body = {"model": self.s.model, "messages": messages, "tools": [_tool(call)],
                    "tool_choice": "auto", "max_tokens": self.s.max_output_tokens}  # fmt: skip
            try:
                resp = self.transport(body)
            except TimeoutError as exc:
                self.usd += self.s.worst_request()
                self.stopped = str(exc)
                steps.append({"actor": "model", "event": "timed out", "detail": str(exc)})
                break
            usage = resp.get("usage") or {}
            if "prompt_tokens" in usage and "completion_tokens" in usage:
                self.usd += self.s.cost(
                    int(usage["prompt_tokens"]), int(usage["completion_tokens"])
                )
            else:
                self.usd += self.s.worst_request()
            choices = resp.get("choices") or [{}]
            message = choices[0].get("message") or {}
            tool_calls = message.get("tool_calls") or []
            self.turns.append({"request": n, "content": message.get("content"),
                               "tool_calls": tool_calls, "usage": usage})  # fmt: skip
            if not tool_calls:
                self.stopped = "the model stopped"
                break
            messages.append({"role": "assistant", "content": message.get("content"),
                             "tool_calls": tool_calls})  # fmt: skip
            for tc in tool_calls:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = None
                if fn.get("name") != call.tool or not _same(args, call.arguments):
                    seen = "rejected: not the task's tool or arguments; nothing was sent"
                    steps.append({"actor": "model", "event": "bad tool call",
                                  "detail": json.dumps(fn)[:300]})  # fmt: skip
                else:
                    sends += 1
                    steps.append({"actor": "agent", "attempt": sends, "event": "calls",
                                  "detail": call.tool})  # fmt: skip
                    seen = attempt(act, steps, outcomes)
                messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": seen})
        else:
            self.stopped = "the request limit was reached"


def live_play(
    choice: Choice, settings: LiveSettings, transport: Transport
) -> tuple[dict[str, Any], float]:
    """A :data:`oncecall.api.app.LiveRunner` body: the trace and the run's cost."""
    run = LiveRun(settings, transport)
    trace = play(choice, agent=run)
    trace["model"] = settings.model
    trace["model_turns"] = run.turns
    trace["stopped"] = run.stopped
    return trace, round(run.usd, 6)


def runner_from_env() -> Callable[[Choice], tuple[dict[str, Any], float]] | None:
    """The live runner if ``ONCECALL_HF_TOKEN`` is set, else None (live mode off).
    ``ONCECALL_LIVE_MODEL`` and ``ONCECALL_LIVE_PRICES`` ("input,output" per million
    tokens) change the model; the token is read here and never logged or returned."""
    token = os.environ.get("ONCECALL_HF_TOKEN")
    if not token:
        return None
    model = os.environ.get("ONCECALL_LIVE_MODEL", DEFAULT_MODEL)
    prices = DEFAULT_PRICES
    if raw := os.environ.get("ONCECALL_LIVE_PRICES"):
        a, b = (float(x) for x in raw.split(","))
        prices = (a, b)
    settings = LiveSettings(model=model, price_in=prices[0], price_out=prices[1])
    transport = http_transport(os.environ.get("ONCECALL_LIVE_BASE_URL", ROUTER), token,
                               settings.timeout_seconds)  # fmt: skip

    def run(choice: Choice) -> tuple[dict[str, Any], float]:
        return live_play(choice, settings, transport)

    return run
