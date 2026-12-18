"""T184: `oncecall demo` tells the story offline: two payments, then one."""

from __future__ import annotations

from oncecall import demo
from oncecall.cli import main

TABLE = """\
  round             without oncecall          with the oncecall proxy
  retry, no key     repeats (2 payments)      safe (1 payment)
  retry, same key   safe (1 payment)          safe (1 payment)
  check --strict    fail                      pass"""


def test_output_is_pinned(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert TABLE in out
    assert out.startswith("oncecall demo: a simulated payments service in this process")
    assert "oncecall init --url" in out and "Use a test instance" in out
    seconds = float(out.rsplit("(ran in ", 1)[1].split(" s)")[0])
    assert seconds < 30


def test_the_payments_come_from_the_services_record() -> None:
    text, held = demo.run()
    assert held
    assert "2 payments" in text and "1 payment)" in text
