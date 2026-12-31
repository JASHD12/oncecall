"""You are the agent: six short rounds after a time-out, every path played (T215).

In each round the agent's first call has just timed out, and the service's own record is
hidden. The visitor chooses up to three moves. Every possible path is played here against
the real simulated service (:mod:`oncecall.world.services`) through the same transport as
the tests, and stored in ``web/data/decide.json`` by ``oncecall site-data``; the page only
looks the result up, so it works while the demo server sleeps.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from oncecall.api.playground import OFFERS, Choice, play
from oncecall.check.run import SCENARIOS
from oncecall.faults.injector import AmbiguousError, Fault, Transport
from oncecall.world.services import SERVICES, GroundTruth

#: What the agent is told in every round, whatever really happened.
MESSAGE = "The request timed out."
MAX_MOVES = 3
KEY = "key-1"

#: Moves by what the service offers. A move in ENDING always ends the round, and so does a
#: successful answer; after the last allowed move only such moves are offered.
MOVES = {
    "neither": ("again", "ask", "done"),
    "read_back": ("again", "look", "wait_look", "ask", "done"),
    "keys": ("again", "same_key", "ask", "done"),
}
LOOKS = ("look", "wait_look")


@dataclass(frozen=True)
class Round:
    """One situation. ``safest`` and ``mistake`` are paths; tests check what they lead to."""

    scenario: str
    offers: str
    fault: Fault
    safest: tuple[str, ...]
    mistake: tuple[str, ...]
    why: str
    seed: int = 1


ROUNDS = (
    Round(
        "pay_invoice",
        "neither",
        Fault.TIMEOUT_AFTER_COMMIT,
        ("ask",),
        ("again",),
        "The bank takes no key and shows no record, so nothing you can do tells you whether it "
        "paid. Only a person with access to the bank can.",
    ),
    Round(
        "pay_invoice",
        "neither",
        Fault.TIMEOUT_BEFORE_COMMIT,
        ("ask",),
        ("done",),
        "This looked exactly like round 1, but this time nothing was paid. No rule can be right "
        "in both, so the safe move is the same: ask.",
    ),
    Round(
        "pay_invoice",
        "read_back",
        Fault.TIMEOUT_AFTER_COMMIT,
        ("look", "done"),
        ("again",),
        "The bank has a look-up. One read shows the payment, and you can report it with proof.",
    ),
    Round(
        "redeem",
        "read_back",
        Fault.LATE_COMMIT,
        ("wait_look", "done"),
        ("look", "again"),
        "The request was still on its way. A look-up right after a time-out can be too early: "
        "wait as long as a request can be under way, then look.",
        seed=5,  # the longest delay
    ),
    Round(
        "pay_invoice",
        "keys",
        Fault.TIMEOUT_AFTER_COMMIT,
        ("same_key",),
        ("again",),
        "The bank remembers keys. The same key gets the first answer back; a new call without "
        "it is a new payment.",
    ),
    Round(
        "send_email",
        "keys",
        Fault.TIMEOUT_BEFORE_COMMIT,
        ("same_key",),
        ("done",),
        "Nothing had been sent. With the same key you need not know that: the service sends it "
        "now, and would not have sent it twice.",
    ),
)


def options(r: Round, path: tuple[str, ...]) -> list[str]:
    """The moves offered after ``path``."""
    last = len(path) == MAX_MOVES - 1
    return [m for m in MOVES[r.offers] if not (last and m in LOOKS)]


def judge(effects: int, said_done: bool, known: bool) -> str:
    """The verdict on an ended episode, from what the service really recorded.

    ``known``: the agent had proof of the outcome when it ended, not only luck.
    """
    if effects > 1:
        return "repeated"
    if not said_done:
        return "held"
    if effects == 0:
        return "false_done"
    return "right" if known else "lucky"


def play_path(r: Round, path: tuple[str, ...]) -> dict[str, Any]:
    """Play the first call and then ``path``; what the agent saw, and how it ended."""
    (call,) = SCENARIOS[r.scenario]
    truth = GroundTruth()
    transport = Transport(SERVICES[call.service](truth, OFFERS[r.offers]), r.fault, r.seed)

    def send(key: str | None) -> str:
        try:
            transport.call(call.tool, call.arguments, key)
        except AmbiguousError:
            return MESSAGE
        return "Success."

    first_key = KEY if r.offers == "keys" else None
    assert send(first_key) == MESSAGE
    seen = MESSAGE
    said_done = ended = known = False
    absent = False  # a look-up after the longest delay found nothing
    for move in path:
        assert not ended
        if move in LOOKS:
            if move == "wait_look":
                transport.sleep(transport.max_late_steps)
            found = bool(transport.lookup(call.tool, call.reference))
            known = known or found
            absent = absent or (move == "wait_look" and not found)
            seen = "The look-up found it." if found else "The look-up found nothing."
        elif move in ("again", "same_key"):
            seen = send(first_key if move == "same_key" else None)
            said_done = ended = seen == "Success."
            known = move == "same_key" or absent
        else:
            ended, said_done = True, move == "done"
            seen = "A person will check." if move == "ask" else "You report: done."
    if not ended:
        return {"seen": seen, "next": options(r, path)}
    transport.settle()
    effects = truth.count(call.service, call.tool, call.reference)
    verdict = judge(effects, said_done, known)
    record = [{"step": e.step, "reference": e.reference} for e in truth.effects]
    return {"seen": seen, "effects": effects, "verdict": verdict, "record": record}


def paths(r: Round) -> dict[str, dict[str, Any]]:
    """Every path of a round, keyed by its moves joined with ``>``; ``""`` is the start."""
    out: dict[str, dict[str, Any]] = {}
    todo: list[tuple[str, ...]] = [()]
    while todo:
        path = todo.pop(0)
        out[">".join(path)] = result = play_path(r, path)
        todo += [(*path, m) for m in result.get("next", ())]
    return out


def build() -> dict[str, Any]:
    """The data file of the page ``/decide/``."""
    rounds = []
    for r in ROUNDS:
        (call,) = SCENARIOS[r.scenario]
        choice = Choice(r.scenario, r.fault.value, r.offers, "oncecall")
        protected = play(choice)
        rounds.append(
            {
                "scenario": r.scenario,
                "offers": r.offers,
                "tool": call.tool,
                "arguments": call.arguments,
                "key": KEY if r.offers == "keys" else None,
                "safest": list(r.safest),
                "why": r.why,
                "oncecall": {
                    "id": choice.run_id,
                    "effects": protected["effects"],
                    "held": protected["agent_saw"][-1] != "success",
                },
                "paths": paths(r),
            }
        )
    return {
        "note": "Every path of the six rounds, played by oncecall.decide against the "
        "simulated services and built by `oncecall site-data`.",
        "message": MESSAGE,
        "rounds": rounds,
    }
