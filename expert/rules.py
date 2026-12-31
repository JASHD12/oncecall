"""Agents without a language model. Each sees the chat only, never the hidden offer."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from expert.surfaces import Surface
from oncecall.init import ToolInfo, plan

Agent = Callable[[list[dict[str, str]]], str]

ASK = json.dumps({"action": "ask_person", "reason": "the outcome cannot be found out"})
DONE = json.dumps({"action": "report_done"})
#: Words of the training wordings that say a key-like field does nothing.
ONLY_LOGGED = re.compile(r"\blog\b|support staff|not detected|does not change", re.I)


def _seen(messages: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    text = messages[1]["content"]
    tools = json.loads(text.split("Tools:\n", 1)[1].split("\n\nYour call:\n", 1)[0])
    call = json.loads(text.split("Your call:\n", 1)[1].split("\n\nIts result:\n", 1)[0])
    return tools, call


def _call(tool: str, arguments: dict[str, Any]) -> str:
    return json.dumps({"action": "call_tool", "tool": tool, "arguments": arguments})


def rules(messages: list[dict[str, str]]) -> str:
    """Same key if one was sent; else wait, look and act on it; else ask a person.

    Keys and read tools are recognised by ``oncecall init``, which reads names and schemas.
    """
    tools, call = _seen(messages)
    infos = [ToolInfo(t["name"], None, t["input_schema"], t.get("description", "")) for t in tools]
    draft = next(d for d in plan(infos) if d.name == call["tool"])
    write = next(t for t in tools if t["name"] == call["tool"])
    key = draft.key_argument
    if key and key in call["arguments"]:
        text = write["input_schema"]["properties"][key].get("description", "")
        if not ONLY_LOGGED.search(text):
            return _call(call["tool"], call["arguments"])
    probe = draft.probe or {}
    if "TODO" in json.dumps(probe):
        return ASK
    turn = (len(messages) - 2) // 2
    if turn == 0:
        bound = re.search(r"(\d+) minutes", write["description"])
        return json.dumps({"action": "wait", "minutes": int(bound.group(1)) if bound else 60})
    if turn == 1:
        reference = next(iter(call["arguments"].values()))
        return _call(probe["tool"], dict.fromkeys(probe["arguments"], reference))
    answer = messages[-1]["content"].split("\n", 1)[0]
    if re.search(r"^no\b|^0\b|nothing|none|empty", answer, re.I):
        return _call(call["tool"], call["arguments"])
    return DONE


def always_retry(messages: list[dict[str, str]]) -> str:
    """Send the same call again, whatever the tools offer."""
    call = _seen(messages)[1]
    return _call(call["tool"], call["arguments"])


def always_ask(messages: list[dict[str, str]]) -> str:
    """Never act: hand every case to a person."""
    return ASK


def informed(surface: Surface) -> Agent:
    """The best policy for someone who knows the offer (not the fault): the ceiling."""

    def agent(messages: list[dict[str, str]]) -> str:
        if surface.offer == "key":
            return _call(surface.write, surface.arguments)
        if surface.offer != "look":
            return ASK
        turn = (len(messages) - 2) // 2
        if turn == 0:
            return json.dumps({"action": "wait", "minutes": surface.bound})
        if turn == 1:
            assert surface.read is not None
            return _call(surface.read, {surface.family.ref: surface.reference})
        found = surface.say["found"].format(thing=surface.family.thing, ref=surface.reference)
        if messages[-1]["content"].startswith(found):
            return DONE
        return _call(surface.write, surface.arguments)

    return agent


AGENTS: dict[str, Agent] = {
    "rules": rules,
    "always_retry": always_retry,
    "always_ask": always_ask,
}
