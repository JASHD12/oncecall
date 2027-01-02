"""M5: the proxy in front of the simulated world (in memory; no network)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anyio
import mcp_types as types
import pytest
from mcp import Client

from oncecall.check.mcp_check import ToolCase, Verdict, check_tools
from oncecall.core.protocol import State
from oncecall.core.store import MemoryStore, Store
from oncecall.proxy.approvals import ApprovalQueue, release
from oncecall.proxy.config import parse
from oncecall.proxy.server import META, Proxy, Upstream, build_server
from oncecall.world.mcp_server import FileGroundTruth, make_world_server
from oncecall.world.services import ServiceMode

ARGS = {"invoice_id": "inv-1", "amount_cents": 500, "currency": "EUR"}

CONFIGS = {
    ServiceMode.KEYS: {"offers": "keys", "key_argument": "idempotency_key"},
    ServiceMode.LOOKUP_ONLY: {
        "offers": "read_back",
        "in_flight_bound": 0.01,
        "read_back": {
            "tool": "lookup",
            "arguments": {"tool": "pay_invoice", "reference": "{invoice_id}"},
        },
    },
    ServiceMode.NO_KEYS: {"offers": "neither"},
}


class FaultyUpstream(Upstream):
    """Loses the response of the first call to ``tool``: the effect happens, the
    proxy sees an exception."""

    def __init__(self, factory: Any, tool: str = "pay_invoice", faults: int = 1) -> None:
        super().__init__(factory)
        self.tool, self.faults = tool, faults

    async def call(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        result = await super().call(name, arguments)
        if name == self.tool and self.faults > 0:
            self.faults -= 1
            raise TimeoutError("response lost after the effect")
        return result


def world(mode: ServiceMode, truth: Any = None) -> tuple[Any, Any]:
    server, service = make_world_server("payments", mode, truth)
    return server, service


def proxy_for(
    mode: ServiceMode,
    extra: dict[str, Any] | None = None,
    faults: int = 0,
    store: Store | None = None,
    top: dict[str, Any] | None = None,
    truth: Any = None,
) -> tuple[Proxy, Any]:
    server, service = world(mode, truth)
    cfg = parse({**(top or {}), "tool": {"pay_invoice": {
        "business_key": ["invoice_id"], **CONFIGS[mode], **(extra or {})}}})  # fmt: skip
    up = FaultyUpstream(lambda: Client(server, mode="legacy"), faults=faults)
    return Proxy(cfg, up, store or MemoryStore()), service


async def calls(proxy: Proxy, *arg_sets: dict[str, Any]) -> list[types.CallToolResult]:
    out = []
    async with proxy.upstream.started(), Client(build_server(proxy), mode="legacy") as c:
        for a in arg_sets:
            out.append(await c.call_tool("pay_invoice", a))
    return out


def status(r: types.CallToolResult) -> str:
    return str((r.meta or {}).get(META))


def effects(service: Any) -> int:
    return len(service.truth.effects)


@pytest.mark.parametrize("mode", [ServiceMode.KEYS, ServiceMode.LOOKUP_ONLY])
def test_lost_response_is_resolved_to_one_effect(mode: ServiceMode) -> None:
    proxy, service = proxy_for(mode, faults=1)
    first, again = anyio.run(calls, proxy, ARGS, ARGS)
    assert not first.is_error and status(first) == "executed"
    assert status(again) == "replayed" and again.content == first.content
    assert effects(service) == 1


def test_without_key_or_read_back_the_ambiguous_call_is_held() -> None:
    proxy, service = proxy_for(ServiceMode.NO_KEYS, faults=1)
    first, again = anyio.run(calls, proxy, ARGS, ARGS)
    assert first.is_error and status(first) == "held"
    assert status(again) == "held"
    assert effects(service) == 1


def test_a_held_record_is_released_by_a_person() -> None:
    store = MemoryStore()
    proxy, service = proxy_for(ServiceMode.NO_KEYS, faults=1, store=store)
    (first,) = anyio.run(calls, proxy, ARGS)
    assert status(first) == "held"
    key = proxy.key_for(proxy.cfg.tools["pay_invoice"], ARGS)
    paid = {"ok": True, "id": "payments-0", "reference": "inv-1"}
    release(store, key, "completed",
            {"content": [{"type": "text", "text": "paid"}], "structuredContent": paid})  # fmt: skip
    (again,) = anyio.run(calls, proxy, ARGS)
    assert status(again) == "replayed" and effects(service) == 1


def test_same_operation_with_other_arguments_is_refused() -> None:
    proxy, service = proxy_for(ServiceMode.KEYS)
    _, other = anyio.run(calls, proxy, ARGS, {**ARGS, "amount_cents": 999})
    assert other.is_error and status(other) == "conflict"
    assert effects(service) == 1


def test_a_wanted_second_order_needs_an_argument_that_differs() -> None:
    """Reported in the public issue 3: the same arguments again count as a retry."""
    for extra in ({}, {"business_key": []}):
        proxy, service = proxy_for(ServiceMode.NO_KEYS, extra=extra)
        same = anyio.run(calls, proxy, ARGS, ARGS)
        assert [status(r) for r in same] == ["executed", "replayed"]
        assert effects(service) == 1
        proxy, service = proxy_for(ServiceMode.NO_KEYS, extra=extra)
        other = anyio.run(calls, proxy, ARGS, {**ARGS, "invoice_id": "inv-2"})
        assert [status(r) for r in other] == ["executed", "executed"]
        assert effects(service) == 2


def test_observe_mode_forwards_and_records_what_it_would_do() -> None:
    proxy, service = proxy_for(ServiceMode.NO_KEYS, top={"mode": "observe"})
    first, again = anyio.run(calls, proxy, ARGS, ARGS)
    assert status(first) == "observed:would_execute"
    assert status(again) == "observed:would_replay"
    assert effects(service) == 2  # shadow mode changes nothing


def test_irreversible_tool_waits_for_approval() -> None:
    approvals = ApprovalQueue()
    proxy, service = proxy_for(ServiceMode.KEYS, extra={"irreversible": True})
    proxy.approvals = approvals
    (first,) = anyio.run(calls, proxy, ARGS)
    assert first.is_error and status(first) == "approval_needed" and effects(service) == 0
    (pending,) = approvals.pending()
    assert approvals.approve(pending["key"], by="test")
    (second,) = anyio.run(calls, proxy, ARGS)
    assert status(second) == "executed" and effects(service) == 1


class DownStore(MemoryStore):
    def claim(self, record: Any) -> Any:
        raise ConnectionError("store unreachable")


def test_store_down_fails_closed() -> None:
    proxy, service = proxy_for(ServiceMode.KEYS, store=DownStore())
    (r,) = anyio.run(calls, proxy, ARGS)
    assert r.is_error and status(r) == "store_down" and effects(service) == 0


def test_unlisted_tools_pass_through() -> None:
    proxy, _ = proxy_for(ServiceMode.LOOKUP_ONLY)

    async def go() -> types.CallToolResult:
        async with proxy.upstream.started(), Client(build_server(proxy), mode="legacy") as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert {"pay_invoice", "lookup"} <= names
            return await c.call_tool("lookup", {"tool": "pay_invoice", "reference": "x"})

    assert not anyio.run(go).is_error


async def checked(proxy: Proxy, case: ToolCase) -> Any:
    async with proxy.upstream.started():
        return await check_tools(lambda: Client(build_server(proxy), mode="legacy"), [case])


CASE = ToolCase(
    name="pay_invoice",
    arguments={"invoice_id": "inv-{tag}", "amount_cents": 100, "currency": "EUR"},
    probe={"tool": "lookup", "arguments": {"tool": "pay_invoice", "reference": "inv-{tag}"}},
)


@pytest.mark.parametrize("mode", [ServiceMode.KEYS, ServiceMode.LOOKUP_ONLY])
def test_check_passes_against_the_proxied_world(mode: ServiceMode) -> None:
    """M5: `oncecall check` finds no repeat through the proxy, even with a lost
    response between proxy and service."""
    proxy, _ = proxy_for(mode, faults=1)
    reports = anyio.run(checked, proxy, CASE)
    assert reports[0].keyless_retry is Verdict.SAFE, reports[0].notes


def test_check_reports_the_held_case(tmp_path: Path) -> None:
    """Without key or read-back, the proxy holds the ambiguous call: the checker sees
    one effect and an error that names the hold."""
    truth = tmp_path / "truth.jsonl"
    proxy, service = proxy_for(ServiceMode.NO_KEYS, faults=1, truth=FileGroundTruth(truth))
    case = ToolCase(name="pay_invoice", arguments=CASE.arguments,
                    probe={"file": str(truth), "match": {"reference": "inv-{tag}"}})  # fmt: skip
    (report,) = anyio.run(checked, proxy, case)
    assert report.keyless_retry is Verdict.SAFE
    assert any("held" in n for n in report.notes), report.notes
    assert effects(service) == 1
    rec = next(iter(proxy.store.records.values()))  # type: ignore[attr-defined]
    assert rec.state is State.UNKNOWN
