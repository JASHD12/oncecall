"""T206: an answer that changes by itself is no evidence, whatever the retry did."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import anyio
import pytest
from mcp import Client
from mcp.server import MCPServer
from mcp_types import ToolAnnotations

from oncecall.check.mcp_check import Outcome, Pause, ToolCase, ToolReport, Verdict, outcome
from oncecall.check.mcp_check import check_tools as check

CASE = ToolCase("put", {"name": "n-{tag}"}, {"tool": "read", "arguments": {}})


class Time:
    """A clock that moves when something takes time."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def run(
    show: Callable[[Time, list[str], int], Any], keep_all: bool = False, takes: float = 0.3
) -> tuple[ToolReport, Time]:
    """Check a store of names that is safe to retry (or, with ``keep_all``, is not).
    ``show`` makes the read tool's answer from the clock, the names and a read counter."""
    time, names, reads = Time(), list[str](), [0]
    server = MCPServer("names")

    @server.tool(annotations=ToolAnnotations(idempotent_hint=True))
    def put(name: str) -> str:
        time.now += takes
        if keep_all or name not in names:
            names.append(name)
        return "ok"

    @server.tool()
    def read() -> dict[str, Any]:
        reads[0] += 1
        return {"names": list(names), "extra": show(time, names, reads[0])}

    async def go() -> list[ToolReport]:
        pause = Pause(1.1, lambda: time.now, time.sleep)
        return await check(lambda: Client(server), [CASE], pause=pause)

    return anyio.run(go)[0], time


MOVING: dict[str, Callable[[Time, list[str], int], Any]] = {
    "a time in whole seconds": lambda time, names, n: int(time.now),
    "a precise time": lambda time, names, n: time.now,
    "a counter of reads": lambda time, names, n: n,
}


@pytest.mark.parametrize("show", MOVING.values(), ids=MOVING.keys())
@pytest.mark.parametrize("keep_all", [False, True])
def test_a_moving_answer_is_an_error_and_never_a_verdict(
    show: Callable[[Time, list[str], int], Any], keep_all: bool
) -> None:
    """Defect 10: a safe tool was reported as `repeats`, and its true hint as false."""
    report, _ = run(show, keep_all)
    assert report.keyless_retry is Verdict.ERROR and not report.hint_false
    assert any("no call in between" in n for n in report.notes)
    assert outcome([report]) is Outcome.INCONCLUSIVE


@pytest.mark.parametrize(("keep_all", "verdict"), [(False, "safe"), (True, "repeats")])
def test_an_answer_that_stands_still_keeps_its_verdict(keep_all: bool, verdict: str) -> None:
    report, time = run(lambda time, names, n: "same", keep_all)
    assert report.keyless_retry.value == verdict and time.slept == [1.1]


def test_the_pause_is_as_long_as_the_gap_between_the_two_reads() -> None:
    """A clock that shows minutes moves during a slow call; a short pause would miss it."""
    report, time = run(lambda time, names, n: int(time.now / 60), takes=70.0)
    assert time.slept == [70.0] and report.keyless_retry is Verdict.ERROR


def test_a_tool_on_the_second_page_is_found() -> None:
    from oncecall.target import all_tools

    class Paged:
        async def list_tools(self, cursor: str | None = None) -> Any:
            page = type("Page", (), {})()
            page.tools, page.next_cursor = (["b"], None) if cursor else (["a"], "2")
            return page

    assert anyio.run(all_tools, Paged()) == ["a", "b"]
