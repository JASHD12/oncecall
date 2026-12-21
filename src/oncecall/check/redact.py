"""Keep credentials out of what `oncecall check` prints and writes (T183).

A report is meant to be shared: pasted in an issue, uploaded by the GitHub Action,
attached to a pull request. It must not carry what the person who ran it used to reach
the server. :class:`Redactor` removes

- user, password, query string and fragment from an address (the path stays);
- everything but the program name of a stdio command, unless ``--show-command``;
- the values of arguments whose names look like secrets (token, key, secret, password,
  authorization, credential), in tool arguments, and those values wherever they appear;
- text shaped like a credential in notes and error messages (``Bearer ...``,
  ``token=...``, ``"api_key": "..."``, well-known key prefixes).
"""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from oncecall.check.mcp_check import ToolCase, ToolReport

MASK = "***"
SECRET_PARTS = frozenset(
    {
        "token",
        "key",
        "apikey",
        "secret",
        "password",
        "passwd",
        "pwd",
        "authorization",
        "auth",
        "credential",
        "credentials",
        "cookie",
    }
)
_KEY_SHAPES = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{8,}|\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{16,}|"
    r"github_pat_[A-Za-z0-9_]{16,}|\bAKIA[0-9A-Z]{16}\b|xox[abprs]-[A-Za-z0-9-]{10,}|"
    r"\bhf_[A-Za-z0-9]{16,}"
)
_BEARER = re.compile(r"(?i)\b(bearer|basic|token)\s+[A-Za-z0-9._~+/=-]{6,}")
_ASSIGNED = re.compile(
    r"""(?ix)
    (["']?[A-Za-z0-9_-]*(?:token|secret|passw(?:or)?d|api[_-]?key|authorization|credential)
     [A-Za-z0-9_-]*["']?\s*[:=]\s*["']?)
    ([^"'\s,;&}\]]+)
    """
)
_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s@]+@")


def is_secret_name(name: str) -> bool:
    """True when a name looks like it holds a credential (``api_key``, ``accessToken``)."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    parts = [p.lower() for p in re.split(r"[\s_.\-]+", spaced) if p]
    return any(p in SECRET_PARTS for p in parts) or "".join(parts) in SECRET_PARTS


def mask_arguments(value: Any, secrets: set[str] | None = None) -> Any:
    """``value`` with the values of secret-looking names masked; collects them in ``secrets``."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if is_secret_name(str(k)) and not isinstance(v, dict | list):
                if secrets is not None and str(v):
                    secrets.add(str(v))
                out[k] = MASK
            else:
                out[k] = mask_arguments(v, secrets)
        return out
    if isinstance(value, list):
        return [mask_arguments(v, secrets) for v in value]
    return value


def safe_url(url: str) -> str:
    """The address without user, password, query string or fragment."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:  # IPv6
        host = f"[{host}]"
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def _url_secrets(url: str) -> set[str]:
    parts = urlsplit(url)
    found = {p for p in (parts.username, parts.password) if p}
    found |= {v for _, v in parse_qsl(parts.query) if len(v) >= 4}
    if parts.query:
        found.add(parts.query)
    if parts.fragment:
        found.add(parts.fragment)
    return found


@dataclass
class Redactor:
    """What one run may show of its target, command line and texts."""

    url: str | None = None
    stdio: str | None = None
    show_command: bool = False
    secrets: set[str] = field(default_factory=set)
    #: ``NAME=VARIABLE`` options: they look like an assigned secret, but only name one.
    named: tuple[str, ...] = ()

    @classmethod
    def for_run(
        cls,
        url: str | None,
        stdio: str | None,
        cases: Iterable[ToolCase] = (),
        show_command: bool = False,
        hidden: Iterable[str] = (),
        headers: Iterable[str] = (),
    ) -> Redactor:
        """``hidden``: values that were read from the environment for this run;
        ``headers``: the options that named them."""
        red = cls(url, stdio, show_command, named=tuple(headers))
        red.secrets |= set(hidden)
        if url:
            red.secrets |= _url_secrets(url)
        if stdio and not show_command:
            red.secrets |= _command_secrets(shlex.split(stdio))
        for case in cases:
            for part in (case.arguments, case.probe or {}, case.setup_calls):
                mask_arguments(part, red.secrets)
        return red

    def target(self) -> str:
        """The server as a report may name it."""
        if self.url:
            return safe_url(self.url)
        return self.program()

    def program(self) -> str:
        if not self.stdio:
            return ""
        if self.show_command:
            return self.stdio
        words = shlex.split(self.stdio)
        # Skip `env` and NAME=value assignments: the program is what they start.
        while words and (os.path.basename(words[0]) == "env" or "=" in words[0]):
            words = words[1:]
        return os.path.basename(words[0]) if words else ""

    def text(self, text: str) -> str:
        """``text`` with every known secret and credential-shaped part masked."""
        if self.url:
            text = text.replace(self.url, self.target())
        for secret in sorted(self.secrets, key=len, reverse=True):
            if len(secret) >= 3:
                text = text.replace(secret, MASK)
        for i, option in enumerate(self.named):
            text = text.replace(option, f"\0{i}\0")
        text = _USERINFO.sub(r"\1", text)
        text = _KEY_SHAPES.sub(MASK, text)
        text = _BEARER.sub(lambda m: f"{m.group(1)} {MASK}", text)
        text = _ASSIGNED.sub(lambda m: m.group(1) + MASK, text)
        for i, option in enumerate(self.named):
            text = text.replace(f"\0{i}\0", option)
        return text

    def value(self, value: Any) -> Any:
        """Every string inside ``value`` passed through :meth:`text`."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {k: self.value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.value(v) for v in value]
        return value

    def report(self, report: ToolReport) -> ToolReport:
        return replace(report, notes=[self.text(n) for n in report.notes])

    def command(
        self,
        *,
        preset: str | None,
        config: Path | None,
        strict: bool = False,
        faults: Iterable[str] = (),
        timeout: float | None = None,
        pass_env: Iterable[str] = (),
    ) -> str:
        """The command that reproduces the run, rebuilt from its options (never ``argv``)."""
        words = ["oncecall", "check"]
        if self.url:
            words += ["--url", self.target()]
        elif self.stdio:
            words += ["--stdio", self.program()]
        for h in self.named:
            words += ["--header", h]
        for name in pass_env:
            words += ["--pass-env", name]
        if preset:
            words += ["--preset", preset]
        elif config is not None:
            words += ["--config", _shown_path(config)]
        if strict:
            words.append("--strict")
        for f in faults:
            words += ["--fault", f]
        if timeout is not None:
            words += ["--timeout", f"{timeout:g}"]
        if self.stdio and not self.show_command:
            return shlex.join(words) + "  # stdio command shortened to its program"
        return shlex.join(words)


def _command_secrets(words: list[str]) -> set[str]:
    """Values a command line passes under a secret-looking name.

    ``--token abc``, ``--api-key=abc``, ``API_KEY=abc`` and key-shaped words.
    """
    found: set[str] = set()
    for i, word in enumerate(words):
        name, eq, val = word.lstrip("-").partition("=")
        if eq and is_secret_name(name) and val:
            found.add(val)
        elif word.startswith("-") and is_secret_name(name) and i + 1 < len(words):
            found.add(words[i + 1])
        found |= set(_KEY_SHAPES.findall(word))
    return found


def _shown_path(path: Path) -> str:
    """A config path as a report may show it: relative to here, or only its name."""
    if not path.is_absolute():
        return str(path)
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return path.name
