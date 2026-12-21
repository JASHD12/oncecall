"""Run the protocol against a real store, clock and service (synchronous)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from oncecall.core.log import DecisionLog
from oncecall.core.protocol import (
    Cas,
    Claim,
    Flags,
    Get,
    Insert,
    Log,
    Now,
    Operation,
    Outcome,
    ReadBack,
    Result,
    Send,
    Sleep,
    StoreDown,
    ToolConfig,
    Unclear,
    call,
)
from oncecall.core.store import Store

SendFn = Callable[[str | None, dict[str, Any]], Outcome]
ReadFn = Callable[[dict[str, Any]], Any]


class Runner:
    """Interprets the protocol's actions; store failures are sent back as ``StoreDown``."""

    def __init__(
        self,
        store: Store,
        send: SendFn,
        read_back: ReadFn | None = None,
        log: DecisionLog | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        flags: Flags = Flags(),  # noqa: B008
    ) -> None:
        self.store, self.send, self.read_back = store, send, read_back
        self.log = log or DecisionLog()
        self.clock, self.sleep, self.flags = clock, sleep, flags

    def call(self, cfg: ToolConfig, op: Operation) -> Result:
        gen = call(cfg, op, self.flags)
        reply: Any = None
        error: BaseException | None = None
        while True:
            try:
                action = gen.throw(error) if error is not None else gen.send(reply)
            except StopIteration as stop:
                result: Result = stop.value
                return result
            error, reply = None, None
            try:
                reply = self._do(action)
            except Exception as exc:
                if isinstance(action, Claim | Insert | Get | Cas):  # fail closed
                    error = StoreDown(f"{type(exc).__name__}: {exc}")
                else:
                    raise

    def _do(self, action: Any) -> Any:
        if isinstance(action, Now):
            return self.clock()
        if isinstance(action, Claim):
            return self.store.claim(action.record)
        if isinstance(action, Insert):
            return self.store.insert(action.record)
        if isinstance(action, Get):
            return self.store.get(action.key)
        if isinstance(action, Cas):
            return self.store.cas(action.key, action.expected, action.record)
        if isinstance(action, Send):
            return self.send(action.downstream_key, action.arguments)
        if isinstance(action, ReadBack):
            if self.read_back is None:
                raise RuntimeError("the tool config offers read-back, but none is set")
            try:
                return self.read_back(action.arguments)
            except Exception as exc:  # a look-up that fails proves nothing
                return _failed_look(exc)
        if isinstance(action, Sleep):
            self.sleep(action.seconds)
            return None
        if isinstance(action, Log):
            self.log.append(action.entry)
            return None
        raise TypeError(f"unknown action {action!r}")


AsyncSendFn = Callable[[str | None, dict[str, Any]], Awaitable[Outcome]]
AsyncReadFn = Callable[[dict[str, Any]], Awaitable[Any]]


class AsyncRunner:
    """The same interpreter for async callers (the proxy). Store calls are short and
    run inline; sends, read-backs and sleeps are awaited."""

    def __init__(
        self,
        store: Store,
        send: AsyncSendFn,
        read_back: AsyncReadFn | None = None,
        log: DecisionLog | None = None,
        clock: Callable[[], float] = time.time,
        flags: Flags = Flags(),  # noqa: B008
    ) -> None:
        self.store, self.send, self.read_back = store, send, read_back
        self.log = log or DecisionLog()
        self.clock, self.flags = clock, flags

    async def call(self, cfg: ToolConfig, op: Operation) -> Result:
        import anyio

        gen = call(cfg, op, self.flags)
        reply: Any = None
        error: BaseException | None = None
        while True:
            try:
                action = gen.throw(error) if error is not None else gen.send(reply)
            except StopIteration as stop:
                result: Result = stop.value
                return result
            error, reply = None, None
            if isinstance(action, Send):
                reply = await self.send(action.downstream_key, action.arguments)
            elif isinstance(action, ReadBack):
                if self.read_back is None:
                    raise RuntimeError("the tool config offers read-back, but none is set")
                try:
                    reply = await self.read_back(action.arguments)
                except Exception as exc:  # a look-up that fails proves nothing
                    reply = _failed_look(exc)
            elif isinstance(action, Sleep):
                await anyio.sleep(action.seconds)
            elif isinstance(action, Now):
                reply = self.clock()
            elif isinstance(action, Log):
                self.log.append(action.entry)
            else:
                try:
                    reply = _store_action(self.store, action)
                except Exception as exc:  # any store failure: fail closed
                    error = StoreDown(f"{type(exc).__name__}: {exc}")


def _failed_look(exc: Exception) -> Unclear:
    return Unclear(f"{type(exc).__name__}: {exc}"[:200], failed=True)


def _store_action(store: Store, action: Any) -> Any:
    if isinstance(action, Claim):
        return store.claim(action.record)
    if isinstance(action, Insert):
        return store.insert(action.record)
    if isinstance(action, Get):
        return store.get(action.key)
    if isinstance(action, Cas):
        return store.cas(action.key, action.expected, action.record)
    raise TypeError(f"unknown action {action!r}")
