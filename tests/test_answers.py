"""What a server's answer proves (T203): the rules, then the proxy in front of servers
that answer the way common MCP servers do. In memory, no network."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import anyio
import mcp_types as types
import pytest
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from oncecall.core.protocol import Kind, Offers, Outcome, State, Unclear
from oncecall.core.store import MemoryStore
from oncecall.proxy import answers
from oncecall.proxy.config import parse
from oncecall.proxy.server import META, Proxy, Upstream, build_server
from oncecall.sim import SimConfig, engine, simulate

PAY = {"invoice_id": "inv-1", "amount_cents": 500}


def answer(text: str | None = None, data: Any = None, error: bool = False) -> types.CallToolResult:
    content = [] if text is None else [types.TextContent(type="text", text=text)]
    return types.CallToolResult(content=content, structured_content=data, is_error=error)


@pytest.mark.parametrize(
    ("template", "text", "hit"),
    [
        ("*insufficient funds*", "Error: Insufficient Funds (acct 7)", True),
        ("insufficient funds", "Error: insufficient funds", False),  # the whole text
        ("No payment for {invoice_id}", "no payment for inv-1", True),
        ("No payment for {invoice_id}", "no payment for inv-10", False),
        ("No payment for {other}", "No payment for {other}", False),  # not an argument
        ("*paid*", "line one\npaid\nline three", True),
        ("a.c", "abc", False),  # not a regular expression
    ],
)
def test_text_templates(template: str, text: str, hit: bool) -> None:
    assert answers.matches(template, text, PAY) is hit


@pytest.mark.parametrize(
    ("result", "found"),
    [
        (answer("[]", {"result": []}), False),
        (answer("x", {"result": [{"id": 1}]}), True),
        (answer("null", {"result": None}), False),
        (answer("0", {"result": 0}), False),
        (answer("true", {"result": True}), True),
        (answer(None), False),  # an empty list from a server without structured content
        (answer("[]"), False),
        (answer('{"payments": []}'), False),
        (answer("x", {"payments": [1], "currency": "EUR"}), True),
        (answer("x", {"count": 0}), False),
        (answer("x", {"payments": [1], "total": 1}), True),
        # Nothing below proves anything.
        (answer("No payment found for inv-1"), None),
        (answer("inv-1"), None),  # one item of a list, or a message: nobody can tell
        (answer("x", {"payments": [], "total": 12}), None),
        (answer("x", {"payments": [], "refunds": []}), None),
        (answer("x", {"errors": ["the database is down"]}), None),
        (answer("x", {"payments": [], "error": "timeout"}), None),
        (answer("x", {"success": False, "payments": []}), None),
        (answer("x", {"status": 404}), None),
        (answer("x", {}), None),
        (answer("[]", {"result": []}, error=True), None),
    ],
)
def test_a_look_up_decides_only_by_a_clear_shape(
    result: types.CallToolResult, found: bool | None
) -> None:
    got = answers.look_up(result, PAY, [], [])
    assert isinstance(got, Unclear) if found is None else got is found


def test_a_template_replaces_the_shape_for_its_side() -> None:
    def look(text: str, found: list[str], absent: list[str]) -> bool | Unclear:
        return answers.look_up(answer(text), PAY, found, absent)

    assert look("inv-1 paid on Monday", ["*paid on*"], ["No payment*"]) is True
    assert look("No payment found", ["*paid on*"], ["No payment*"]) is False
    assert isinstance(look("try later", ["*paid on*"], ["No payment*"]), Unclear)
    assert isinstance(look("No payment paid on", ["*paid on*"], ["No payment*"]), Unclear)
    assert isinstance(look('["other"]', ["*paid on*"], []), Unclear)
    assert look("[]", ["*paid on*"], []) is False


def test_a_look_up_argument_keeps_its_type() -> None:
    assert answers.fill("{amount_cents}", PAY) == 500
    assert answers.fill("ref-{amount_cents}", PAY) == "ref-500"
    assert answers.fill(7, PAY) == 7


def test_schema_check_skips_a_schema_it_cannot_use() -> None:
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
    assert answers.argument_problem(schema, {"n": 1}) is None
    assert "n" in str(answers.argument_problem(schema, {"n": "x"}))
    assert "required" in str(answers.argument_problem(schema, {}))
    assert answers.argument_problem({"type": 7}, {}) is None
    assert answers.argument_problem({"$ref": "https://example.invalid/s.json"}, {}) is None
    assert answers.argument_problem(None, {}) is None


# The proxy in front of a bank ----------------------------------------------------------


class Bank:
    """Pays invoices; ``errors`` is said after paying, ``says`` is the look-up's answer."""

    def __init__(self, errors: list[str] | None = None, says: Any = None) -> None:
        self.paid: list[str] = []
        self.keys: set[str] = set()
        self.seen: list[dict[str, Any]] = []
        self.errors, self.says = errors or [], says
        self.server = MCPServer("bank")

        @self.server.tool()
        def pay_invoice(invoice_id: str, amount_cents: int, idempotency_key: str = "") -> str:
            self.seen.append({"id": invoice_id, "amount": amount_cents, "key": idempotency_key})
            if amount_cents > 1000:
                raise ToolError("insufficient funds")
            if not idempotency_key or idempotency_key not in self.keys:
                self.paid.append(invoice_id)
                self.keys.add(idempotency_key)
            if self.errors:
                raise ToolError(self.errors.pop(0))
            return "paid"

        @self.server.tool()
        def find_payment(invoice_id: str) -> Any:
            if isinstance(self.says, Exception):
                raise self.says
            if self.says is not None:
                return self.says
            return {"payments": [p for p in self.paid if p == invoice_id]}


class Lossy(Upstream):
    """No answer to the first payment, ``before`` or ``after`` the bank acted."""

    def __init__(self, factory: Any, lost: str) -> None:
        super().__init__(factory)
        self.lost = lost

    async def call(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        lost, self.lost = (self.lost, "") if name == "pay_invoice" else ("", self.lost)
        if lost == "before":
            raise TimeoutError("no answer")
        result = await super().call(name, arguments)
        if lost == "after":
            raise TimeoutError("no answer")
        return result


def protect(bank: Bank, offers: str, lost: str = "", **extra: Any) -> Proxy:
    tool: dict[str, Any] = {"offers": offers, "business_key": ["invoice_id"], **extra}
    tool |= {"in_flight_bound": 0.02, "poll_seconds": 0.001}
    if offers == "keys":
        tool["key_argument"] = "idempotency_key"
    if offers == "read_back":
        look = {"tool": "find_payment", "arguments": {"invoice_id": "{invoice_id}"}}
        tool["read_back"] = look | extra.get("read_back", {})
    proxy = parse({"tool": {"pay_invoice": tool}})
    return Proxy(proxy, Lossy(lambda: Client(bank.server), lost), MemoryStore())


def pay(proxy: Proxy, *amounts: int) -> list[tuple[str, str]]:
    """(status, text) of one call per amount, all for the same invoice."""

    async def go() -> list[tuple[str, str]]:
        out = []
        async with proxy.upstream.started(), Client(build_server(proxy)) as client:
            for amount in amounts:
                r = await client.call_tool("pay_invoice", {**PAY, "amount_cents": amount})
                out.append((str((r.meta or {})[META]), answers.text_of(r)))
        return out

    return anyio.run(go)


@pytest.mark.parametrize(
    ("offers", "first", "second"),
    [("keys", "executed", "replayed"), ("read_back", "executed", "replayed"),
     ("neither", "held", "held")],
)  # fmt: skip
def test_an_error_after_the_payment_never_pays_twice(offers: str, first: str, second: str) -> None:
    """Defect 1: the bank pays, then answers with an error."""
    bank = Bank(errors=["the request to the bank timed out"])
    got = pay(protect(bank, offers), 500, 500)
    assert [s for s, _ in got] == [first, second] and bank.paid == ["inv-1"]
    if offers == "neither":
        assert "timed out" in got[0][1] and "rejected_text" in got[0][1]


@pytest.mark.parametrize("says", [{"payments": []}, {"count": 0}])
def test_an_empty_answer_of_the_look_up_is_not_a_payment(says: Any) -> None:
    """Defect 2: these counted as found, so the agent heard success without a payment."""
    bank = Bank(says=says)
    assert pay(protect(bank, "read_back", "before"), 500)[0][0] == "executed"
    assert bank.paid == ["inv-1"]


def test_an_answer_in_words_needs_a_template() -> None:
    """Defect 2: 'No payment found' counted as found."""
    bank = Bank(says="No payment found for inv-1")
    assert pay(protect(bank, "read_back", "before"), 500)[0][0] == "held" and not bank.paid
    bank = Bank(says="No payment found for inv-1")
    look = {"not_found_text": ["No payment found for {invoice_id}"]}
    got = pay(protect(bank, "read_back", "before", read_back=look), 500)
    assert got[0][0] == "executed" and bank.paid == ["inv-1"]


def test_a_failed_look_up_holds_the_call() -> None:
    """Defect 3: it counted as 'not found', so the bank paid again."""
    bank = Bank(says=ToolError("the database is locked"))
    got = pay(protect(bank, "read_back", "after"), 500, 500)
    assert [s for s, _ in got] == ["held", "held"] and bank.paid == ["inv-1"]


def test_a_protected_tool_is_listed_without_an_output_schema() -> None:
    """Defect 4: the look-up's answer did not fit the payment tool's schema, and the
    client raised on every such call. A person's answer after a release has the same
    problem, so it holds for every protected tool; observe mode changes nothing."""
    bank = Bank()

    async def schemas(proxy: Proxy) -> dict[str, Any]:
        async with proxy.upstream.started(), Client(build_server(proxy)) as client:
            return {t.name: t.output_schema for t in (await client.list_tools()).tools}

    assert anyio.run(schemas, protect(bank, "read_back"))["pay_invoice"] is None
    assert anyio.run(schemas, protect(bank, "keys"))["pay_invoice"] is None
    watching = protect(bank, "keys")
    watching.cfg = replace(watching.cfg, mode="observe")
    assert anyio.run(schemas, watching)["pay_invoice"] is not None
    assert pay(protect(bank, "read_back", "after"), 500)[0][0] == "executed"


def test_an_ordinary_refusal_with_a_look_up_needs_no_setting() -> None:
    bank = Bank()
    (refused, text), corrected = pay(protect(bank, "read_back"), 5000, 500)
    assert refused == "failed" and "insufficient funds" in text
    assert corrected[0] == "executed" and bank.paid == ["inv-1"]


@pytest.mark.parametrize("offers", ["keys", "neither"])
def test_a_named_refusal_can_be_corrected(offers: str) -> None:
    """Defect 11: the corrected call was refused for good."""
    bank = Bank()
    proxy = protect(bank, offers, rejected_text=["*insufficient funds*"])
    got = pay(proxy, 5000, 500, 700)
    assert [s for s, _ in got] == ["failed", "executed", "conflict"]
    assert "the first call is done" in got[2][1]
    assert bank.paid == ["inv-1"]
    assert len({s["key"] for s in bank.seen}) == 1  # the key stays the same


@pytest.mark.parametrize("offers", ["keys", "neither"])
def test_an_unnamed_refusal_is_held(offers: str) -> None:
    bank = Bank()
    got = pay(protect(bank, offers), 5000, 500)
    assert [s for s, _ in got] == ["held", "conflict"] and not bank.paid
    assert "the first call is held" in got[1][1]


def test_an_error_sent_as_an_ordinary_result_does_not_block_the_retry() -> None:
    """Defect 13: 'Database error: ...' without the error mark was stored as the result."""
    server, paid, locked = MCPServer("bank"), [], [True]

    @server.tool()
    def pay_invoice(invoice_id: str, amount_cents: int) -> str:
        if locked:
            locked.pop()
            return "Database error: database is locked"
        paid.append(invoice_id)
        return "paid"

    bank = Bank()
    bank.server = server
    got = pay(protect(bank, "neither", rejected_text=["Database error: *"]), 500, 500)
    assert [s for s, _ in got] == ["failed", "executed"] and paid == ["inv-1"]


def test_arguments_are_checked_before_anything_is_sent() -> None:
    bank = Bank()
    proxy = protect(bank, "keys")

    async def go() -> types.CallToolResult:
        async with proxy.upstream.started(), Client(build_server(proxy)) as client:
            return await client.call_tool("pay_invoice", {**PAY, "amount_cents": "a lot"})

    r = anyio.run(go)
    assert (r.meta or {})[META] == "invalid_arguments" and "nothing was sent" in answers.text_of(r)
    assert not bank.seen and not proxy.store.records  # type: ignore[attr-defined]
    assert pay(proxy, 500)[0][0] == "executed"


@pytest.mark.parametrize(
    "bad",
    [{"rejected_text": "a text"}, {"rejected_text": [1]}, {"offers": "read_back"},
     {"offers": "read_back", "read_back": {"arguments": {}}},
     {"offers": "read_back", "read_back": {"tool": "f", "found_text": "x"}},
     {"error_means": "maybe"}],
)  # fmt: skip
def test_a_wrong_setting_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="pay"):
        parse({"tool": {"pay": bad}})


# The simulator finds both old mistakes ---------------------------------------------------


def test_the_simulator_catches_an_error_taken_as_proof(monkeypatch: Any) -> None:
    def guess(kind: Kind, *args: Any, answered: bool = False, **kw: Any) -> Outcome:
        return Outcome(Kind.NOT_EXECUTED if answered else kind, *args, **kw)

    monkeypatch.setattr(engine, "Outcome", guess)
    cfg = SimConfig(offers=Offers.NEITHER)
    assert any(not simulate(cfg, seed).ok for seed in range(100))


def test_the_simulator_catches_an_unclear_look_up_taken_as_not_found(monkeypatch: Any) -> None:
    monkeypatch.setattr(engine, "Unclear", lambda *a, **kw: None)
    cfg = SimConfig(offers=Offers.READ_BACK)
    assert any(not simulate(cfg, seed).ok for seed in range(100))


def test_the_new_faults_happen() -> None:
    reports = [simulate(SimConfig(offers=Offers.READ_BACK), seed) for seed in range(60)]
    reasons = [e.get("reason", "") for r in reports for e in r.log]
    assert any("look-up unclear" in r for r in reasons)
    assert any(e["event"] == "failed" and "error answer" in e["reason"]
               for r in reports for e in r.log if "reason" in e)  # fmt: skip
    assert {e["state"] for r in reports for e in r.log} >= {State.UNKNOWN.value}
