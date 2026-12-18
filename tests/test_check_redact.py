"""T183: reports safe to share; the JSON follows its committed schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema
import pytest

from oncecall.check import report
from oncecall.check.redact import Redactor, is_secret_name, mask_arguments, safe_url
from oncecall.cli import main

# Built at run time so this file holds no credential-shaped text.
PASSWORD = "pw-" + "q7" * 6
QUERY_TOKEN = "qt-" + "z9" * 6
CMD_TOKEN = "ct-" + "k3" * 6
ARG_TOKEN = "at-" + "m5" * 6
SECRETS = (PASSWORD, QUERY_TOKEN, CMD_TOKEN, ARG_TOKEN, "alice")


def config(tmp_path: Path) -> Path:
    path = tmp_path / "check.toml"
    path.write_text(
        '[[tool]]\nname = "pay_invoice"\n'
        'arguments = { invoice_id = "inv-{tag}", amount_cents = 5, currency = "EUR",'
        f' api_token = "{ARG_TOKEN}" }}\n'
        'key_argument = "idempotency_key"\n'
        '[tool.probe]\ntool = "lookup"\n'
        'arguments = { tool = "pay_invoice", reference = "inv-{tag}" }\n'
    )
    return path


def outputs(tmp_path: Path, capsys: pytest.CaptureFixture[str], *target: str) -> list[str]:
    cfg = config(tmp_path)
    texts = []
    for name in ("r.md", "r.html", "r.json"):
        main(["check", *target, "--config", str(cfg), "--json", "--report", str(tmp_path / name)])
        texts += [capsys.readouterr().out, (tmp_path / name).read_text()]
    return texts


def test_no_credential_in_any_report_over_stdio(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The token rides along in the command line (as an environment assignment) and in a
    # tool argument.
    cmd = (
        f"env API_TOKEN={CMD_TOKEN} {sys.executable} -m oncecall.cli world --service payments "
        f"--mode keys --truth {tmp_path / 'truth.jsonl'}"
    )
    texts = outputs(tmp_path, capsys, "--stdio", cmd)
    for text in texts:
        for secret in SECRETS:
            assert secret not in text
        assert str(tmp_path) not in text  # nor the local path of the command's arguments
    data = json.loads(texts[0])
    jsonschema.validate(data, report.schema())
    assert data["target"] == Path(sys.executable).name
    assert data["reports"][0]["arguments"]["api_token"] == "***"
    assert data["reports"][0]["arguments"]["currency"] == "EUR"
    assert "--show-command" not in data["command"] and "shortened" in data["command"]


def test_no_credential_in_any_report_for_an_address(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://alice:{PASSWORD}@127.0.0.1:{port}/mcp?token={QUERY_TOKEN}"
    texts = outputs(tmp_path, capsys, "--url", url, "--timeout", "3")
    for text in texts:
        for secret in SECRETS:
            assert secret not in text, secret
    data = json.loads(texts[-1])
    jsonschema.validate(data, report.schema())
    assert data["result"] == "error"
    assert data["target"] == f"http://127.0.0.1:{port}/mcp"


def test_show_command_names_the_whole_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cmd = f"{sys.executable} -m oncecall.cli world --service payments --mode keys"
    main(["check", "--stdio", cmd, "--preset", "payments", "--json", "--show-command"])
    data = json.loads(capsys.readouterr().out)
    jsonschema.validate(data, report.schema())
    assert data["target"] == cmd and data["result"] == "pass"


def test_every_outcome_validates() -> None:
    from oncecall.check.mcp_check import Outcome, ToolReport, Verdict

    r = ToolReport("t", Verdict.NO_PROBE, Verdict.NOT_APPLICABLE, {}, False,
                   fault_rounds={"late_commit": Verdict.ERROR})  # fmt: skip
    for result in Outcome:
        doc = report.document([r], target="x", command="c", result=result, error="e")
        jsonschema.validate(doc, report.schema())


def test_names_and_texts() -> None:
    for name in ("api_key", "accessToken", "Authorization", "password", "x-api-key", "SECRET"):
        assert is_secret_name(name), name
    for name in ("keyword", "reference", "monkey", "idempotent", "author"):
        assert not is_secret_name(name), name
    found: set[str] = set()
    masked = mask_arguments({"a": 1, "nested": {"client_secret": "s3cr3t"}}, found)
    assert masked == {"a": 1, "nested": {"client_secret": "***"}} and found == {"s3cr3t"}
    assert safe_url("https://u:p@h:1/x?y=z#f") == "https://h:1/x"
    red = Redactor()
    note = 'retry returned an error: {"api_key": "abc12345"} Authorization: Bearer abc.def.ghi'
    assert "abc12345" not in red.text(note) and "abc.def.ghi" not in red.text(note)
    assert red.text("token=t0k3n&x=1") == "token=***&x=1"
