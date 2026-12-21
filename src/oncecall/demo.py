"""``oncecall demo``: the whole story in one command, offline (T184).

A simulated payments service (``oncecall.world``) runs in this process. The payments
preset of ``oncecall check`` runs against it twice: directly, and through the oncecall
proxy (``oncecall.proxy``) in front of it. Each round pays one invoice, treats the
response as lost, and sends the same call again, as an MCP client must after a broken
stream. The payments in each column are counted in the service's own record of effects,
not taken from the verdict. No config, no network, no second terminal; nothing real is
charged.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import anyio
from mcp import Client

from oncecall.check import report
from oncecall.check.mcp_check import Pause, ToolReport, Verdict, check_tools, load_config, outcome
from oncecall.core.store import MemoryStore
from oncecall.proxy.config import parse
from oncecall.proxy.server import Proxy, build_server
from oncecall.proxy.upstream import Upstream
from oncecall.world.mcp_server import make_world_server
from oncecall.world.services import GroundTruth, ServiceMode

#: The proxy in front of the service: it gives every payment a key derived from the
#: invoice, so a retry without a key is sent with the same key (docs/DESIGN.md).
PROXY_CONFIG: dict[str, Any] = {
    "tool": {
        "pay_invoice": {
            "offers": "keys",
            "business_key": ["invoice_id"],
            "key_argument": "idempotency_key",
        }
    }
}


@dataclass
class Column:
    """One run of the preset: the verdicts and the payments each round made."""

    report: ToolReport
    payments: dict[str, int]
    result: str


def _payments(truth: GroundTruth, start: int, rounds: list[str]) -> dict[str, int]:
    """Payments per round, from the service's record (each round has its own invoice)."""
    by_invoice: dict[str, int] = {}
    for effect in truth.effects[start:]:
        by_invoice[effect.reference] = by_invoice.get(effect.reference, 0) + 1
    counts = list(by_invoice.values())
    return {name: counts[i] if i < len(counts) else 0 for i, name in enumerate(rounds)}


ROUNDS = ["retry, no key", "retry, same key"]


async def _run() -> tuple[Column, Column]:
    cases = load_config(report.preset_path("payments"))
    truth = GroundTruth()
    server, _ = make_world_server("payments", ServiceMode.KEYS, truth)
    still = Pause(minimum=0.0)  # this service's answers never change by themselves

    start = len(truth.effects)
    direct = await check_tools(lambda: Client(server, mode="legacy"), cases, pause=still)
    plain = Column(direct[0], _payments(truth, start, ROUNDS), outcome(direct, strict=True).value)

    upstream = Upstream(lambda: Client(server, mode="legacy"))
    proxy = Proxy(parse(PROXY_CONFIG), upstream, MemoryStore())
    start = len(truth.effects)
    async with upstream.started():
        proxied = await check_tools(
            lambda: Client(build_server(proxy), mode="legacy"), cases, pause=still
        )
    guarded = Column(
        proxied[0], _payments(truth, start, ROUNDS), outcome(proxied, strict=True).value
    )
    return plain, guarded


def _cell(verdict: Verdict, payments: int) -> str:
    noun = "payment" if payments == 1 else "payments"
    return f"{verdict.value} ({payments} {noun})"


def render(plain: Column, guarded: Column) -> str:
    """The side-by-side table the command prints (pinned by tests/test_demo.py)."""
    rows = [
        ("round", "without oncecall", "with the oncecall proxy"),
        (
            ROUNDS[0],
            _cell(plain.report.keyless_retry, plain.payments[ROUNDS[0]]),
            _cell(guarded.report.keyless_retry, guarded.payments[ROUNDS[0]]),
        ),
        (
            ROUNDS[1],
            _cell(plain.report.same_key_retry, plain.payments[ROUNDS[1]]),
            _cell(guarded.report.same_key_retry, guarded.payments[ROUNDS[1]]),
        ),
        ("check --strict", plain.result, guarded.result),
    ]
    table = [f"  {a:<18}{b:<26}{c}" for a, b, c in rows]
    return "\n".join(
        [
            "oncecall demo: a simulated payments service in this process (nothing is charged).",
            "Each round pays one invoice, loses the response, and sends the same call again,",
            "as an MCP client does after a broken connection. Payments are counted in the",
            "service's own record.",
            "",
            *table,
            "",
            "Without protection the retry pays the invoice twice. Through the proxy the same",
            "retry pays it once: the proxy gives the call a key made from the invoice, and the",
            "service recognises the second call.",
            "",
            "Next: test your own server with `oncecall init --url <your server>` (writes a",
            "draft oncecall.toml), then `oncecall check --url <your server> --config",
            "oncecall.toml`. Use a test instance: check really calls the write tools.",
        ]
    )


def run() -> tuple[str, bool]:
    """The printed text and whether the story held (direct repeats, proxied does not)."""
    started = time.monotonic()
    plain, guarded = anyio.run(_run)
    held = (
        plain.report.keyless_retry is Verdict.REPEATS
        and guarded.report.keyless_retry is Verdict.SAFE
        and guarded.report.same_key_retry is Verdict.SAFE
    )
    took = time.monotonic() - started
    return render(plain, guarded) + f"\n\n(ran in {took:.1f} s)", held
