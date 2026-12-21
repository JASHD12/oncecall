"""Shared by all tests."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """The checker's pause before its last read is for servers with a clock; the servers
    of these tests have none. `test_check_moves.py` tests the pause itself."""
    monkeypatch.setattr("oncecall.check.mcp_check.SETTLE_SECONDS", 0.0)
