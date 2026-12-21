"""Where a server is and how to connect to it: an address or a command, with its key.

A key never stands in a command, a file or a log: ``--header NAME=VARIABLE`` and
``--pass-env VARIABLE`` name an environment variable, and its value is read here. A
started server gets only the variables that are named, besides the SDK's safe defaults.
"""

from __future__ import annotations

import contextlib
import os
import re
import shlex
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mcp import Client, StdioServerParameters


class TargetError(ValueError):
    """The address, command or key of a server cannot be used."""


def _variable(name: str, environ: Mapping[str, str]) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise TargetError(f"the environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Target:
    url: str | None = None
    command: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    env: dict[str, str] = field(default_factory=dict, repr=False)

    @classmethod
    def read(
        cls,
        url: str | None,
        stdio: str | None,
        headers: Sequence[str] = (),
        pass_env: Sequence[str] = (),
        environ: Mapping[str, str] | None = None,
    ) -> Target:
        """From command-line options; ``headers`` are ``NAME=VARIABLE``."""
        environ = os.environ if environ is None else environ
        if headers and not url:
            raise TargetError("--header needs an address (HTTP); use --pass-env for a command")
        if pass_env and url:
            raise TargetError("--pass-env needs a command (stdio); use --header for an address")
        named = {}
        for item in headers:
            name, sep, variable = item.partition("=")
            if not sep or not re.fullmatch(r"[A-Za-z0-9-]+", name):
                raise TargetError(
                    "--header takes NAME=VARIABLE, for example Authorization=API_AUTH"
                )
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable):
                # Do not repeat the text: it may be a key given by mistake.
                text = "takes the name of an environment variable, not the value itself"
                raise TargetError(f"--header {name}= {text}")
            named[name] = _variable(variable, environ)
        env = {name: _variable(name, environ) for name in pass_env}
        try:
            command = shlex.split(stdio) if stdio else []
        except ValueError as exc:
            raise TargetError(f"the command cannot be read: {exc}") from None
        if not url and not command:
            raise TargetError("the command is empty")
        return cls(url, command, named, env)

    def secrets(self) -> set[str]:
        """Values that must not appear in any output, also without their scheme."""
        values = {*self.headers.values(), *self.env.values()}
        return values | {v.split(None, 1)[1] for v in self.headers.values() if " " in v}

    def factory(
        self, timeout: float, mode: str | None = None, url: str | None = None
    ) -> Callable[[], Client]:
        """Makes a new client each time; ``url`` replaces the address (a fault proxy)."""
        options: dict[str, Any] = {"read_timeout_seconds": timeout}
        if mode:
            options["mode"] = mode

        def make() -> Client:
            address = url or self.url
            if not address:
                program, *args = self.command
                return Client(
                    StdioServerParameters(command=program, args=args, env=self.env or None),
                    **options,
                )
            if not self.headers:
                return Client(address, **options)
            return Client(_with_headers(address, self.headers), **options)

        return make


@contextlib.asynccontextmanager
async def _with_headers(url: str, headers: dict[str, str]) -> AsyncIterator[Any]:
    """The SDK's HTTP transport with fixed headers. The SDK follows a redirect only on the
    same origin, so the headers do not leave the server."""
    import httpx2
    from mcp.client.streamable_http import streamable_http_client

    timeout = httpx2.Timeout(30.0, read=300.0)  # the SDK's own defaults
    async with (
        httpx2.AsyncClient(headers=headers, timeout=timeout) as http,
        streamable_http_client(url, http_client=http) as streams,
    ):
        yield streams


def first_error(exc: BaseException) -> str:
    """One line for an exception, looking inside exception groups."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    return f"{type(exc).__name__}: {text}"[:300] if text else type(exc).__name__


async def all_tools(client: Client) -> list[Any]:
    """Every page of the tool list. A server that repeats a cursor ends the list."""
    tools: list[Any] = []
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        page = await client.list_tools(cursor=cursor) if cursor else await client.list_tools()
        tools += page.tools
        cursor = page.next_cursor
        if not cursor or cursor in seen:
            return tools
        seen.add(cursor)
