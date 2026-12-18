"""T122: practice servers on the demo, one world per sandbox, with limits."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from oncecall.api.app import create_app
from oncecall.api.practice import Practice
from oncecall.cli import main
from oncecall.world.services import ServiceMode

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The API with its practice servers, served over real HTTP."""
    db = tmp_path_factory.mktemp("practice") / "api.db"
    port = _free_port()
    config = uvicorn.Config(
        create_app(str(db), practice_new_per_minute=20, practice_per_minute=1000),
        host="127.0.0.1",
        port=port,
        log_level="error",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


def _new(base: str) -> dict[str, Any]:
    req = urllib.request.Request(f"{base}/api/practice", method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return dict(json.loads(resp.read()))


def _check(capsys: pytest.CaptureFixture[str], *target: str) -> tuple[int, Any]:
    code = main(["check", *target, "--preset", "payments", "--json"])
    data = json.loads(capsys.readouterr().out)
    for field in ("target", "command"):  # where it ran, not what it found
        data.pop(field)
    return code, data


@pytest.mark.parametrize("mode", [m.value for m in ServiceMode])
def test_check_against_a_practice_server_matches_the_local_world(
    mode: str, base: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made = _new(base)
    url = base + made["path"].format(service="payments", mode=mode)
    remote = _check(capsys, "--url", url)
    truth = tmp_path / "truth.jsonl"
    cmd = f"{sys.executable} -m oncecall.cli world --service payments --mode {mode} --truth {truth}"
    local = _check(capsys, "--stdio", cmd)
    assert remote == local
    assert made["services"]["payments"] == "payments" and "simulated" in made["notice"]


def test_each_sandbox_has_its_own_world(base: str, capsys: pytest.CaptureFixture[str]) -> None:
    a, b = (_new(base)["sandbox"] for _ in range(2))
    assert a != b
    first = _check(capsys, "--url", f"{base}/practice/{a}/payments/keys/mcp")
    other = _check(capsys, "--url", f"{base}/practice/{b}/payments/keys/mcp")
    assert first == other, "a fresh sandbox starts from an empty world"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _post(client: TestClient, path: str) -> Any:
    return client.post(path, json=INIT, headers=HEADERS)


def test_limits_idle_count_and_calls(tmp_path: Path) -> None:
    clock = Clock()
    practice = Practice(clock, idle_seconds=60, max_sandboxes=2, max_calls=2)
    app = create_app(str(tmp_path / "a.db"), practice=practice, clock=clock)
    with TestClient(app) as client:
        a = client.post("/api/practice").json()["sandbox"]
        client.post("/api/practice")
        assert client.post("/api/practice").status_code == 429, "at most two sandboxes"
        assert _post(client, f"/practice/{a}/payments/keys/mcp").status_code == 200
        assert _post(client, f"/practice/{a}/orders/no_keys/mcp").status_code == 200
        assert _post(client, f"/practice/{a}/payments/keys/mcp").status_code == 429
        clock.now += 61
        assert _post(client, f"/practice/{a}/payments/keys/mcp").status_code == 404, "expired"
        assert client.post("/api/practice").status_code == 200, "expired places are freed"


def test_bad_addresses_and_per_client_limit(tmp_path: Path) -> None:
    clock = Clock()
    app = create_app(str(tmp_path / "a.db"), clock=clock, practice_per_minute=2,
                     practice_new_per_minute=1)  # fmt: skip
    with TestClient(app) as client:
        sid = client.post("/api/practice").json()["sandbox"]
        assert client.post("/api/practice").status_code == 429, "one new sandbox a minute"
        assert _post(client, f"/practice/{sid}/bank/keys/mcp").status_code == 404
        assert _post(client, f"/practice/{sid}/payments/keys").status_code == 404
        assert _post(client, f"/practice/{sid}/payments/all/mcp").status_code == 404
        assert _post(client, f"/practice/{sid}/payments/keys/mcp").status_code == 429
        clock.now += 61
        assert _post(client, "/practice/nope/payments/keys/mcp").status_code == 404


def test_practice_stores_nothing(tmp_path: Path) -> None:
    app = create_app(str(tmp_path / "a.db"))
    with TestClient(app) as client:
        sid = client.post("/api/practice").json()["sandbox"]
        _post(client, f"/practice/{sid}/payments/keys/mcp")
        assert client.get("/api/stats").json()["days"] == []


@pytest.mark.parametrize("service", ["payments", "orders", "notify"])
def test_init_then_check_on_a_practice_server_needs_no_edit(
    service: str, base: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T172: `oncecall init` drafts a config that `check` runs as written."""
    made = _new(base)
    url = base + made["path"].format(service=service, mode="keys")
    out = tmp_path / "oncecall.toml"
    assert main(["init", "--url", url, "--out", str(out)]) == 0
    assert "0 TODO" in capsys.readouterr().out
    assert main(["check", "--url", url, "--config", str(out), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["result"] == "pass" and data["no_evidence"] == []
    assert all(r["same_key_retry"] == "safe" for r in data["reports"])
