"""T021: the helper server authors call from their own tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from oncecall.testing import assert_retry_safe
from oncecall.world.mcp_server import make_world_server
from oncecall.world.services import ServiceMode

EXAMPLE = Path(__file__).resolve().parent.parent / "docs" / "examples" / "check-payments.toml"


def test_passes_for_a_server_that_honours_keys() -> None:
    server, _ = make_world_server("payments", ServiceMode.KEYS)
    assert_retry_safe(server, EXAMPLE)


@pytest.mark.parametrize("mode", [ServiceMode.NO_KEYS, ServiceMode.LOOKUP_ONLY])
def test_fails_for_servers_without_keys(mode: ServiceMode) -> None:
    server, _ = make_world_server("payments", mode)
    with pytest.raises(AssertionError, match="pay_invoice"):
        assert_retry_safe(server, EXAMPLE)


def test_strict_fails_on_keyless_repeat() -> None:
    server, _ = make_world_server("payments", ServiceMode.KEYS)
    with pytest.raises(AssertionError):
        assert_retry_safe(server, EXAMPLE, strict=True)
