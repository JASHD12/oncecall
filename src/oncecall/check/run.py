"""Run scripted calls against the simulated world and count their effects."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from oncecall.check.clients import BlindRetrier, CarefulClient, Outcome, Status, ToolConfig
from oncecall.faults.injector import Fault, Transport
from oncecall.world.services import SERVICES, GroundTruth, ServiceMode

ClientName = Literal["blind", "careful"]


@dataclass(frozen=True)
class Call:
    """One intended effect: a write tool of a service with its arguments."""

    service: str
    tool: str
    arguments: dict[str, Any]

    @property
    def reference(self) -> str:
        spec = SERVICES[self.service].tool_spec(self.tool)
        return str(self.arguments[spec.reference_field])


INVOICE: dict[str, Any] = {"invoice_id": "inv-1001", "amount_cents": 4999, "currency": "EUR"}

#: Named scenarios; each is a list of intended effects on one service, in order.
SCENARIOS: dict[str, tuple[Call, ...]] = {
    "pay_invoice": (Call("payments", "pay_invoice", INVOICE),),
    "redeem": (Call("orders", "redeem", {"order_ref": "ord-7", "fund": "F1", "units": 12.5}),),
    "send_email": (
        Call(
            "notify",
            "send_email",
            {"message_ref": "msg-3", "to": "a@example.org", "subject": "Hi"},
        ),
    ),
    # Two instalments of one plan with the same amount: both are intended.
    "two_instalments": (
        Call(
            "orders",
            "instalment",
            {"instalment_ref": "sip-1-2026-11", "plan": "sip-1", "amount_cents": 50000},
        ),
        Call(
            "orders",
            "instalment",
            {"instalment_ref": "sip-1-2026-12", "plan": "sip-1", "amount_cents": 50000},
        ),
    ),
}


@dataclass(frozen=True)
class RunResult:
    client: ClientName
    mode: ServiceMode
    fault: Fault
    seed: int
    outcomes: tuple[Outcome, ...]
    effects: tuple[int, ...]  # effects per intended call, from ground truth

    @property
    def outcome(self) -> Outcome:
        return self.outcomes[0]

    @property
    def duplicated(self) -> bool:
        """Some intended effect happened more than once."""
        return any(n > 1 for n in self.effects)

    @property
    def suppressed(self) -> int:
        """Intended effects the client reported done although they never happened.

        A call held as ``unknown`` is not counted: it is visible to a human.
        """
        return sum(
            1
            for o, n in zip(self.outcomes, self.effects, strict=True)
            if o.status is Status.DONE and n == 0
        )

    @property
    def wrong_success(self) -> bool:
        """The client reported success but an effect did not happen exactly once."""
        return any(
            o.status is Status.DONE and n != 1
            for o, n in zip(self.outcomes, self.effects, strict=True)
        )


def run_calls(
    client: ClientName,
    calls: Sequence[Call],
    mode: ServiceMode,
    fault: Fault,
    seed: int,
    in_flight_bound: int = 5,
    max_late_steps: int = 5,
) -> RunResult:
    """Run intended calls in order on one service; the fault hits the first attempt."""
    names = {c.service for c in calls}
    if len(names) != 1:
        raise ValueError("a scenario uses exactly one service")
    truth = GroundTruth()
    service = SERVICES[names.pop()](truth, mode)
    transport = Transport(service, fault, seed, max_late_steps=max_late_steps)
    outcomes: list[Outcome] = []
    for call in calls:
        if client == "blind":
            outcomes.append(BlindRetrier().run(transport, call.tool, call.arguments))
        else:
            spec = service.tool(call.tool)
            cfg = ToolConfig(
                call.tool,
                spec.reference_field,
                mode.honours_keys,
                mode.has_lookup,
                in_flight_bound,
            )
            outcomes.append(CarefulClient(cfg).run(transport, call.tool, call.arguments))
    transport.settle()
    effects = tuple(truth.count(c.service, c.tool, c.reference) for c in calls)
    return RunResult(client, mode, fault, seed, tuple(outcomes), effects)


def run_scenario(
    client: ClientName,
    scenario: str,
    mode: ServiceMode,
    fault: Fault,
    seed: int,
    in_flight_bound: int = 5,
    max_late_steps: int = 5,
) -> RunResult:
    """Run a named scenario from :data:`SCENARIOS`."""
    return run_calls(
        client, SCENARIOS[scenario], mode, fault, seed, in_flight_bound, max_late_steps
    )


def run_payment(
    client: ClientName,
    mode: ServiceMode,
    fault: Fault,
    seed: int,
    in_flight_bound: int = 5,
    max_late_steps: int = 5,
) -> RunResult:
    """Pay one invoice under one fault."""
    return run_scenario(client, "pay_invoice", mode, fault, seed, in_flight_bound, max_late_steps)
