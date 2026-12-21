"""What an operator needs (T205): the commands ``pending``, ``approve`` and ``release``
see what the proxy sees, in SQLite and in Postgres (the latter only in CI)."""

from __future__ import annotations

import dataclasses
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio
import mcp_types as types
import pytest
from mcp import Client

from oncecall.cli import main
from oncecall.core.keys import about
from oncecall.core.protocol import Record, State
from oncecall.core.store import MemoryStore, SQLiteStore, Store
from oncecall.once import Held, once
from oncecall.proxy.approvals import ApprovalQueue, one_key, release, tool_result
from oncecall.proxy.config import load, parse
from oncecall.proxy.server import Proxy, build_server, open_store
from oncecall.world.services import ServiceMode
from tests.test_proxy import ARGS, FaultyUpstream, effects, status, world

PG = os.environ.get("ONCECALL_TEST_POSTGRES_URL")
NEEDS_PG = pytest.mark.skipif(not PG, reason="needs ONCECALL_TEST_POSTGRES_URL (set in CI)")
TABLES = ("oncecall_records", "oncecall_approvals")
CONFIG = """
store = "{store}"
{top}
[tool.pay_invoice]
offers = "neither"
business_key = ["invoice_id"]
{tool}
"""


def postgres(statement: str) -> Any:
    import psycopg

    assert PG is not None
    with psycopg.connect(PG, autocommit=True) as conn:
        return conn.execute(statement)


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=NEEDS_PG)])
def spec(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[str]:
    if request.param == "sqlite":
        yield str(tmp_path / "store.db")
        return
    for table in TABLES:
        postgres(f"DROP TABLE IF EXISTS {table}")
    yield str(PG)


class Setup:
    """A proxy built from a config file, and the commands run against the same file."""

    def __init__(self, tmp_path: Path, spec: str, faults: int = 0, top: str = "", tool: str = ""):
        self.path = tmp_path / "proxy.toml"
        self.path.write_text(CONFIG.format(store=spec, top=top, tool=tool))
        server, self.bank = world(ServiceMode.NO_KEYS)
        cfg = load(self.path)
        upstream = FaultyUpstream(lambda: Client(server, mode="legacy"), faults=faults)
        self.proxy = Proxy(cfg, upstream, open_store(spec), ApprovalQueue(spec))

    def pay(self, **changes: Any) -> types.CallToolResult:
        async def go() -> types.CallToolResult:
            server = build_server(self.proxy)
            async with Client(server, mode="legacy") as client:
                return await client.call_tool("pay_invoice", {**ARGS, **changes})

        async def started() -> types.CallToolResult:
            async with self.proxy.upstream.started():
                return await go()

        return anyio.run(started)

    def run(self, command: str) -> int:
        """Run a command exactly as a refusal prints it."""
        words = command.split()
        assert words[0] == "oncecall"
        return main(words[1:])


def words(result: types.CallToolResult) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)


def commands(result: types.CallToolResult) -> list[str]:
    return [c for c in re.findall(r"`([^`]+)`", words(result)) if c.startswith("oncecall")]


def waiting(setup: Setup, capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    capsys.readouterr()
    assert setup.run(f"oncecall pending --config {setup.path}") == 0
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_a_held_call_is_listed_and_released_with_the_printed_command(
    spec: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Defect 6: the printed key was cut to 16 characters, which `release` refused, and
    `pending` did not show the call."""
    setup = Setup(tmp_path, spec, faults=1)
    held = setup.pay()
    assert status(held) == "held"
    (item,) = waiting(setup, capsys)
    assert item["waits_for"] == "release" and item["tool"] == "pay_invoice"
    assert item["arguments"] == {"invoice_id": "inv-1"} and "response lost" in item["reason"]
    assert item["sent"].startswith("20")
    completed, *_ = commands(held)
    assert item["key"] in completed and completed.endswith("--verified completed")
    assert setup.run(completed) == 0
    assert 'pay_invoice {"invoice_id": "inv-1"} is now done' in capsys.readouterr().out
    again = setup.pay()
    assert status(again) == "replayed" and "A person checked" in words(again)
    assert effects(setup.bank) == 1 and waiting(setup, capsys) == []


def test_released_as_not_executed_runs_once_more(
    spec: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup = Setup(tmp_path, spec, faults=1)
    key = str((setup.pay().meta or {})["oncecall/key"])
    setup.bank.truth.effects.clear()  # the person found no payment
    release_it = f"oncecall release {key[:12]} --config {setup.path} --verified not-executed"
    assert setup.run(release_it + " --by ana") == 0
    record = setup.proxy.store.get(key)
    assert record is not None and record.note is not None and record.note["released_by"] == "ana"
    assert status(setup.pay()) == "executed" and status(setup.pay()) == "replayed"
    assert effects(setup.bank) == 1
    capsys.readouterr()
    assert setup.run(release_it) == 2  # nothing is held any more
    assert "no held call" in capsys.readouterr().err


def test_an_approval_reaches_the_proxy(
    spec: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Defect 7: with Postgres the queue was in memory, so `approve` never arrived."""
    setup = Setup(tmp_path, spec, tool="irreversible = true")
    asked = setup.pay()
    assert status(asked) == "approval_needed" and effects(setup.bank) == 0
    (item,) = waiting(setup, capsys)
    assert item["waits_for"] == "approval" and item["arguments"] == ARGS
    (approve,) = commands(asked)
    assert setup.run(approve) == 0
    assert '"amount_cents": 500' in capsys.readouterr().out
    assert status(setup.pay()) == "executed" and waiting(setup, capsys) == []


def test_an_approval_covers_only_the_arguments_it_was_given_for(tmp_path: Path) -> None:
    setup = Setup(tmp_path, str(tmp_path / "s.db"), tool="irreversible = true")
    (approve,) = commands(setup.pay())
    assert setup.run(approve) == 0
    assert status(setup.pay(amount_cents=999_999)) == "approval_needed"
    key = setup.proxy.key_for(setup.proxy.cfg.tools["pay_invoice"], ARGS)
    failed = Record(key, "any", State.FAILED, 1, 0.0)
    setup.proxy.store.claim(failed)  # the service refused the approved call
    assert status(setup.pay(amount_cents=999_999)) == "approval_needed"
    assert status(setup.pay()) == "executed" and effects(setup.bank) == 1


def test_records_made_by_the_first_version_still_work(
    spec: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Version 0.1.0 made the tables without `note`; the column is added on opening."""
    real = "REAL" if spec != PG else "DOUBLE PRECISION"
    old = (
        "CREATE TABLE oncecall_records (key TEXT PRIMARY KEY, request_hash TEXT NOT NULL,"
        " state TEXT NOT NULL, attempt INTEGER NOT NULL,"
        f" lease_until {real} NOT NULL, downstream_key TEXT, response TEXT, sent_at {real})"
    )
    row = f"INSERT INTO oncecall_records VALUES ('{'a' * 64}','h','unknown',1,5.0,NULL,'null',4.0)"
    if spec == PG:
        postgres(old)
        postgres(row)
    else:
        with sqlite3.connect(spec) as db:
            db.execute(old)
            db.execute(row)
    for _ in range(2):  # opening it twice adds the column once
        (record,) = open_store(spec).held()
        assert record.key == "a" * 64 and record.note is None
    setup = Setup(tmp_path, spec)
    (item,) = waiting(setup, capsys)
    assert item["tool"] is None and item["sent"] == "1970-01-01T00:00:04+00:00"


def test_old_records_are_deleted_only_if_the_config_says_so(spec: str, tmp_path: Path) -> None:
    """Defect 9: DESIGN.md promised it, and nothing did it."""
    day = 86400.0
    for top, gone in (("", False), ("retention_days = 30", True)):
        setup = Setup(tmp_path, spec, top=top)
        start = setup.proxy.clock()
        assert status(setup.pay(invoice_id="old")) in ("executed", "replayed")
        setup.proxy.clock = lambda start=start: start + 31 * day
        setup.proxy._next_purge = 0.0
        setup.pay(invoice_id="new")
        key = setup.proxy.key_for(setup.proxy.cfg.tools["pay_invoice"], {"invoice_id": "old"})
        assert (setup.proxy.store.get(key) is None) is gone


def test_an_approval_does_not_outlive_its_record(tmp_path: Path) -> None:
    setup = Setup(tmp_path, str(tmp_path / "s.db"), top="retention_days = 1",
                  tool="irreversible = true")  # fmt: skip
    (approve,) = commands(setup.pay())
    assert setup.run(approve) == 0 and status(setup.pay()) == "executed"
    now = setup.proxy.clock()
    setup.proxy.clock = lambda: now + 3 * 86400
    assert status(setup.pay()) == "approval_needed" and effects(setup.bank) == 1


@pytest.mark.parametrize("value", ["0", "-1", "true", '"90"'])
def test_a_useless_retention_is_refused(tmp_path: Path, value: str) -> None:
    with pytest.raises(ValueError, match="retention_days"):
        Setup(tmp_path, str(tmp_path / "s.db"), top=f"retention_days = {value}")


def test_a_key_may_be_cut_but_must_name_one_call() -> None:
    a, b = "a" * 20, "a" * 13 + "b" * 7
    assert one_key(a[:14], [a, b], "call") == a and one_key(a, [a, b], "call") == a
    for start, why in (("aaaa", "at least 12"), ("a" * 12, "2 keys"), ("c" * 12, "no call")):
        with pytest.raises(ValueError, match=why):
            one_key(start, [a, b], "call")


def test_of_two_people_who_release_at_once_one_wins() -> None:
    class Slow(MemoryStore):
        """Another person releases between this one's look and its write."""

        def cas(self, key: str, expected: int, record: Record) -> bool:
            if record.state is State.FAILED:
                release_now = dataclasses.replace(record, state=State.DONE, response="paid")
                assert super().cas(key, expected, release_now)
            return super().cas(key, expected, record)

    store = Slow()
    store.claim(Record("k" * 64, "h", State.UNKNOWN, 1, 0.0))
    with pytest.raises(ValueError, match="changed"):
        release(store, "k" * 64, "not_executed")
    assert store.records["k" * 64].state is State.DONE


def test_an_operators_answer_becomes_a_tool_result() -> None:
    full = {"content": [{"type": "text", "text": "paid"}]}
    assert tool_result(full) is full
    for given in (None, 7, {"id": "pay-1"}):
        types.CallToolResult.model_validate(tool_result(given))
    assert tool_result({"id": "pay-1"})["structuredContent"] == {"id": "pay-1"}


def test_wrong_use_of_the_commands_is_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "c.toml"
    for store, why in ((":memory:", "in memory"), (str(tmp_path / "none.db"), "no store at")):
        config.write_text(CONFIG.format(store=store, top="", tool=""))
        assert main(["pending", "--config", str(config)]) == 2
        assert why in capsys.readouterr().err
    assert not (tmp_path / "none.db").exists()
    assert main(["pending", "--config", str(tmp_path / "missing.toml")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_once_records_what_was_held() -> None:
    store: Store = SQLiteStore()

    @once(store, business_key=["invoice"], name="pay")
    def pay(invoice: str, note: str) -> None:
        raise TimeoutError("no answer")

    for _ in range(2):  # the second time the reason comes from the record
        with pytest.raises(Held, match="no answer"):
            pay("inv-1", "private")
    (record,) = store.held()
    assert record.note is not None
    assert (record.note["tool"], record.note["arguments"]) == ("pay", {"invoice": "inv-1"})


def test_long_values_are_cut() -> None:
    shown = about("send", {"body": "x" * 1000, "n": 1}, None)["arguments"]
    assert shown["n"] == 1 and len(shown["body"]) < 210


@NEEDS_PG
def test_a_broken_connection_is_replaced_and_the_failed_call_is_not_repeated() -> None:
    from oncecall.core.store_postgres import PostgresStore

    assert PG is not None
    store = PostgresStore(PG)
    pid = store.conn.info.backend_pid
    postgres(f"SELECT pg_terminate_backend({pid})")
    with pytest.raises(Exception, match=r"terminat|closed|lost"):
        store.get("x")
    assert store.get("x") is None


class Broken(MemoryStore):
    def get(self, key: str) -> Record | None:
        raise ConnectionError("store unreachable")


@pytest.mark.parametrize(("mode", "paid"), [("enforce", 0), ("observe", 1)])
def test_a_store_that_is_down(mode: str, paid: int) -> None:
    """Enforce refuses before anything is sent; observe never stands in the way."""
    server, bank = world(ServiceMode.NO_KEYS)
    cfg = parse({"mode": mode, "tool": {"pay_invoice": {"offers": "neither",
                 "business_key": ["invoice_id"], "irreversible": True}}})  # fmt: skip
    proxy = Proxy(cfg, FaultyUpstream(lambda: Client(server, mode="legacy"), faults=0), Broken())

    async def go() -> types.CallToolResult:
        async with proxy.upstream.started():
            return await proxy.call_tool("pay_invoice", ARGS)

    result = anyio.run(go)
    assert result.is_error is (mode == "enforce") and effects(bank) == paid
