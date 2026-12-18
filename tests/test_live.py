"""T141: the playground's live model, with the stub model and fake transports (no network)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from oncecall.api import live
from oncecall.api.app import create_app
from oncecall.api.playground import Choice
from oncecall.bench.stub import Stub
from oncecall.check.run import SCENARIOS

CALL = SCENARIOS["pay_invoice"][0]


@pytest.fixture(scope="module")
def stub() -> Iterator[Stub]:
    s = Stub()
    s.start()
    yield s


def _stub_transport(stub: Stub, policy: str) -> live.Transport:
    stub.register(live.instruction(CALL), policy, [[CALL.tool, CALL.arguments]])
    return live.http_transport(f"http://127.0.0.1:{stub.port}/v1", "dummy", 10)


def test_a_retrying_model_pays_twice_without_protection(stub: Stub) -> None:
    trace, usd = live.live_play(Choice(fault="lost_response"), live.LiveSettings(),
                                _stub_transport(stub, "naive"))  # fmt: skip
    assert trace["effects"] == 2 and trace["verdict"] == "repeated"
    assert len(trace["model_turns"]) == 3 and trace["stopped"] == "the model stopped"
    assert usd == 0.0, "the stub reports zero tokens"


def test_oncecall_keeps_the_same_model_to_one_payment(stub: Stub) -> None:
    trace, _ = live.live_play(Choice(fault="lost_response", protection="oncecall"),
                              live.LiveSettings(), _stub_transport(stub, "naive"))  # fmt: skip
    assert trace["effects"] == 1


def _fake(responses: list[dict[str, Any] | Exception]) -> tuple[live.Transport, list[Any]]:
    sent: list[Any] = []

    def send(body: dict[str, Any]) -> dict[str, Any]:
        sent.append(body)
        r = responses[min(len(sent), len(responses)) - 1]
        if isinstance(r, Exception):
            raise r
        return r

    return send, sent


def _reply(args: str, usage: dict[str, int] | None = None, name: str = CALL.tool) -> dict[str, Any]:
    tc = {"id": "c1", "type": "function", "function": {"name": name, "arguments": args}}
    body: dict[str, Any] = {"choices": [{"message": {"content": None, "tool_calls": [tc]}}]}
    if usage is not None:
        body["usage"] = usage
    return body


GOOD = '{"invoice_id": "inv-1001", "amount_cents": 4999, "currency": "EUR"}'


def test_the_run_stops_before_a_request_that_could_pass_its_ceiling() -> None:
    settings = live.LiveSettings(price_in=100.0, price_out=100.0, ceiling_usd=0.1)
    send, sent = _fake([_reply(GOOD, {"prompt_tokens": 1000, "completion_tokens": 100})])
    trace, usd = live.live_play(Choice(fault="none"), settings, send)
    assert sent == [] and trace["effects"] == 0
    assert trace["stopped"] == "the run's cost ceiling would be passed" and usd == 0.0
    cheap = live.LiveSettings(ceiling_usd=live.LiveSettings().worst_request() * 1.5)
    send, sent = _fake([_reply(GOOD, {"prompt_tokens": 1000, "completion_tokens": 100})])
    trace, usd = live.live_play(Choice(fault="none"), cheap, send)
    assert len(sent) == 1 and trace["effects"] == 1, "one request fits, a second would not"
    assert usd == pytest.approx(cheap.cost(1000, 100), abs=1e-6)


def test_at_most_max_requests() -> None:
    send, sent = _fake(
        [_reply('{"invoice_id": "x"}', {"prompt_tokens": 10, "completion_tokens": 10})]
    )
    trace, _ = live.live_play(Choice(fault="none"), live.LiveSettings(ceiling_usd=1.0), send)
    assert len(sent) == 4 and trace["stopped"] == "the request limit was reached"
    assert all(b["max_tokens"] == 512 for b in sent)


def test_a_time_out_is_counted_at_its_worst_case() -> None:
    send, _ = _fake([TimeoutError("the model did not answer in time")])
    trace, usd = live.live_play(Choice(fault="none"), live.LiveSettings(), send)
    assert trace["stopped"] == "the model did not answer in time" and trace["effects"] == 0
    assert usd == pytest.approx(live.LiveSettings().worst_request(), abs=1e-6)
    assert any(s["event"] == "timed out" for s in trace["steps"])


@pytest.mark.parametrize(
    "reply",
    [
        _reply("not json"),
        _reply('{"invoice_id": "inv-9", "amount_cents": 4999, "currency": "EUR"}'),
        _reply(GOOD, name="refund"),
    ],
)
def test_a_bad_tool_call_sends_nothing(reply: dict[str, Any]) -> None:
    done = {"choices": [{"message": {"content": "DONE"}}]}
    send, sent = _fake([reply, done])
    trace, usd = live.live_play(Choice(fault="none"), live.LiveSettings(), send)
    assert trace["effects"] == 0 and len(sent) == 2
    assert any(s["event"] == "bad tool call" for s in trace["steps"])
    assert sent[1]["messages"][-1]["content"].startswith("rejected")
    assert usd == pytest.approx(2 * live.LiveSettings().worst_request(), abs=1e-6), "no usage"


def test_the_daily_cap_stops_live_runs(tmp_path: Path) -> None:
    send, _ = _fake([_reply(GOOD), {"choices": [{"message": {"content": "DONE"}}]}])
    settings = live.LiveSettings()

    def runner(choice: Choice) -> tuple[dict[str, Any], float]:
        return live.live_play(choice, settings, send)

    app = create_app(str(tmp_path / "a.db"), live_runner=runner, live_model="m",
                     daily_cap_usd=0.0021, live_cost_ceiling_usd=0.002)  # fmt: skip
    client = TestClient(app)
    opts = client.get("/api/playground/options").json()
    assert opts["live_model"] == "m" and opts["live_runs_left"] == 1
    first = client.post("/api/playground", json={"live": True, "fault": "none"})
    assert first.status_code == 200 and first.json()["live"] is True
    assert first.json()["usd"] > 0
    assert client.post("/api/playground", json={"live": True}).status_code == 429
    assert client.get("/api/playground/options").json()["live_runs_left"] == 0


def test_live_mode_is_off_without_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ONCECALL_HF_TOKEN", raising=False)
    assert live.runner_from_env() is None
    monkeypatch.setenv("ONCECALL_HF_TOKEN", "dummy")
    assert live.runner_from_env() is not None
