"""Where oncecall finds its files: in the installed package, or in a checkout (T170).

`check`, `demo`, `init`, `reproduce` and the presets work from an installed wheel: what
they read at run time is package data (``oncecall/check/presets``, ``oncecall/check/schema``
and, in a wheel, ``oncecall/data``, which the build copies from ``audit/targets`` and the
published audit round). In a checkout the same files are read from the repository, so
there is one copy of each. Commands that write the repository's results (`audit`,
`site-data`, `bench`, ...) need a checkout and say so in one sentence.
"""

from __future__ import annotations

from pathlib import Path

#: Where the repository root is when this module runs from a checkout
#: (``src/oncecall/``). Modules that write the repository's results use it; whether it
#: is really a checkout is :func:`checkout`.
REPO = Path(__file__).resolve().parents[2]
_CANDIDATE = REPO
#: The published audit round that `reproduce` compares against.
PUBLISHED_ROUND = "round3"


class CheckoutNeeded(RuntimeError):
    """The command reads or writes files that exist only in a checkout of the repository."""


def checkout() -> Path | None:
    """The repository root when running from a checkout, else ``None`` (a wheel)."""
    root = _CANDIDATE
    if (root / "pyproject.toml").is_file() and (root / "audit" / "targets").is_dir():
        return root
    return None


def require_checkout(command: str) -> Path:
    """The repository root, or :class:`CheckoutNeeded` with one sentence for the user."""
    root = checkout()
    if root is None:
        raise CheckoutNeeded(
            f"`oncecall {command}` needs a checkout of the repository "
            "(git clone https://github.com/JASHD12/oncecall, then run it there with uv run); "
            "an installed package has check, demo, init and reproduce."
        )
    return root


def _package_data() -> Path:
    return Path(__file__).resolve().parent / "data"


def audit_targets() -> Path:
    """The folder with the audit targets (``*.toml``)."""
    root = checkout()
    return root / "audit" / "targets" if root else _package_data() / "targets"


def published_results() -> Path:
    """The published audit round (``docs/AUDIT.md`` is rendered from it)."""
    name = f"{PUBLISHED_ROUND}.json"
    root = checkout()
    return root / "audit" / "results" / name if root else _package_data() / "results" / name
