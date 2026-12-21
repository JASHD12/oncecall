"""The playground: one scripted agent, one simulated service, one fault, menus only.

The agent sends the scenario's call and, if the call fails, sends it once more,
which is what many retry layers do. With protection on, both sends go through the
reference core (the ``once`` decorator, the same code as the proxy), configured for
what the service offers. Every attempt, every decision and every real effect is
recorded in the trace, and the effect count comes from the service's ground truth,
which the agent cannot see. Nothing here talks to a model or a network.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from oncecall.check.run import SCENARIOS, Call
from oncecall.core.log import DecisionLog
from oncecall.core.protocol import Offers, ToolConfig
from oncecall.core.store import MemoryStore
from oncecall.faults.injector import Fault, Transport
from oncecall.once import OnceError, once
from oncecall.world.services import SERVICES, GroundTruth, ServiceMode, ValidationError

SCENARIO_CHOICES = ("pay_invoice", "redeem", "send_email")
FAULT_CHOICES = (
    "none",
    "lost_response",
    "timeout_after_commit",
    "timeout_before_commit",
    "late_commit",
    "error_after_commit",
    "duplicate_delivery",
)
#: What the service offers to make a retry safe, and the service mode that offers it.
OFFERS = {
    "keys": ServiceMode.KEYS,
    "read_back": ServiceMode.LOOKUP_ONLY,
    "neither": ServiceMode.NO_KEYS,
}
PROTECTIONS = ("none", "oncecall")


@dataclass(frozen=True)
class Choice:
    scenario: str = "pay_invoice"
    fault: str = "lost_response"
    offers: str = "keys"
    protection: str = "none"

    def validate(self) -> None:
        for value, allowed, name in (
            (self.scenario, SCENARIO_CHOICES, "scenario"),
            (self.fault, FAULT_CHOICES, "fault"),
            (self.offers, tuple(OFFERS), "offers"),
            (self.protection, PROTECTIONS, "protection"),
        ):
            if value not in allowed:
                raise ValueError(f"{name} must be one of {', '.join(allowed)}")

    @property
    def run_id(self) -> str:
        """The permanent name of the scripted run of this choice: the same choice always
        gives the same run, so nothing has to be stored to show it again (T214)."""
        return "-".join(("rec", self.scenario, self.fault, self.offers, self.protection))


def all_choices() -> Iterator[Choice]:
    """Every combination of the menus."""
    for combo in itertools.product(SCENARIO_CHOICES, FAULT_CHOICES, OFFERS, PROTECTIONS):
        yield Choice(*combo)


def choice_of(run_id: str) -> Choice | None:
    """The choice behind a permanent run id, or None."""
    return next((c for c in all_choices() if c.run_id == run_id), None)


#: An agent gets ``act`` (one send through the chosen protection), the intended call,
#: the trace's steps and the outcomes list to append to.
Agent = Callable[[Callable[[], Any], Call, list[dict[str, Any]], list[str]], None]


def attempt(act: Callable[[], Any], steps: list[dict[str, Any]], outcomes: list[str]) -> str:
    """One send; returns and records what the agent sees: "success", the refusal or the error."""
    try:
        act()
    except OnceError as exc:
        outcomes.append(f"{type(exc).__name__}: {exc}")
        steps.append({"actor": "oncecall", "event": "refused", "detail": outcomes[-1]})
        return outcomes[-1]
    except Exception as exc:
        outcomes.append(f"error: {type(exc).__name__}: {exc}"[:200])
        return outcomes[-1]
    outcomes.append("success")
    return "success"


def scripted_agent(
    act: Callable[[], Any], call: Call, steps: list[dict[str, Any]], outcomes: list[str]
) -> None:
    """Try, and try once more after a failure; a refusal is not retried."""
    for n in (1, 2):
        steps.append({"actor": "agent", "attempt": n, "event": "calls", "detail": call.tool})
        seen = attempt(act, steps, outcomes)
        if seen == "success" or not seen.startswith("error"):
            break


def play(choice: Choice, seed: int = 1, agent: Agent | None = None) -> dict[str, Any]:
    """Run one playground case and return its trace. ``agent`` defaults to the scripted
    agent; the live model (``oncecall.api.live``) is another agent on the same world."""
    choice.validate()
    (call,) = SCENARIOS[choice.scenario]
    truth = GroundTruth()
    service = SERVICES[call.service](truth, OFFERS[choice.offers])
    transport = Transport(service, Fault(choice.fault), seed)
    steps: list[dict[str, Any]] = []

    def send(key: str | None) -> dict[str, Any]:
        before = len(truth.effects)
        n = transport.attempts + 1
        try:
            response = transport.call(call.tool, call.arguments, key)
        except Exception as exc:
            steps.append(
                {
                    "actor": "service",
                    "attempt": n,
                    "event": "failed",
                    "detail": type(exc).__name__ + ": " + str(exc),
                    "effects_now": len(truth.effects) - before,
                }
            )
            raise
        steps.append(
            {
                "actor": "service",
                "attempt": n,
                "event": "answered",
                "detail": "ok",
                "effects_now": len(truth.effects) - before,
            }
        )
        return response

    log = DecisionLog()
    if choice.protection == "none":

        def act() -> Any:
            return send(None)

    else:
        offers = choice.offers
        kwargs: dict[str, Any] = {
            "offers": offers,
            "business_key": ["reference"],
            "not_executed": (ValidationError,),
            "config": ToolConfig(
                Offers(offers),
                in_flight_bound=float(transport.max_late_steps + 1),
                poll_seconds=1.0,
            ),
            "log": log,
            "clock": lambda: float(transport.step),
            "sleep": lambda s: transport.sleep(max(1, math.ceil(s))),
        }
        if offers == "keys":
            kwargs["key_argument"] = "key"
        if offers == "read_back":
            kwargs["read_back"] = lambda a: (
                {"ids": found} if (found := transport.lookup(call.tool, call.reference)) else None
            )

        @once(MemoryStore(), **kwargs)
        def protected(reference: str, key: str | None = None) -> Any:
            # The operation is named by the business reference (spec.reference_field).
            return send(key)

        def act() -> Any:
            return protected(call.reference)

    outcomes: list[str] = []
    (agent or scripted_agent)(act, call, steps, outcomes)
    transport.settle()  # late commits land before effects are counted
    effects = truth.count(call.service, call.tool, call.reference)
    return {
        "choice": choice.__dict__,
        "seed": seed,
        "agent_saw": outcomes,
        "effects": effects,
        "verdict": "repeated" if effects > 1 else ("once" if effects == 1 else "not done"),
        "steps": steps,
        "decisions": [
            {k: v for k, v in e.items() if k not in ("hash", "prev")} for e in log.entries
        ],
        "ground_truth": [
            {"seq": e.seq, "tool": e.tool, "reference": e.reference, "step": e.step}
            for e in truth.effects
        ],
    }
