"""``@once``: the reference protocol around a Python function that has a side effect.

    store = SQLiteStore("oncecall.db")

    @once(store, offers="keys", key_argument="idempotency_key", business_key=["invoice_id"])
    def pay_invoice(invoice_id: str, amount_cents: int, idempotency_key: str | None = None):
        return payments.pay(invoice_id, amount_cents, idempotency_key=idempotency_key)

A call claims the operation in the store, sends, and settles. A second call of the same
operation returns the stored result instead of a second effect. When the outcome of a
send is unknown, the protocol reconciles as the service allows (re-send with the same
key, or read back); if it cannot tell, it raises ``Held`` and does not guess.

Return values are stored, so they must be JSON-serialisable. Exceptions in
``not_executed`` mean "nothing happened" (a validation error); every other exception
is treated as ambiguous (the effect may have happened).
"""

from __future__ import annotations

import functools
import inspect
import time
from collections.abc import Callable
from typing import Any, TypeVar

from oncecall.core.keys import about, operation_key, request_hash
from oncecall.core.log import DecisionLog
from oncecall.core.protocol import (
    Flags,
    Kind,
    Offers,
    Operation,
    Outcome,
    Result,
    Status,
    ToolConfig,
)
from oncecall.core.runner import AsyncRunner, Runner
from oncecall.core.store import Store

F = TypeVar("F", bound=Callable[..., Any])

__all__ = [
    "Conflict",
    "Held",
    "InProgress",
    "LostLease",
    "NotExecuted",
    "OnceError",
    "StoreUnavailable",
    "once",
]


class OnceError(Exception):
    """The protocol refused or could not finish; nothing new was sent unless stated."""

    def __init__(self, result: Result, key: str) -> None:
        super().__init__(f"{result.status.value}: {result.detail or 'see the decision log'}")
        self.status, self.detail, self.key = result.status, result.detail, key


class Held(OnceError):
    """The outcome is unknown. A person must check the service, then release the record."""


class Conflict(OnceError):
    """The same operation key was used with different arguments."""


class InProgress(OnceError):
    """Another caller holds the operation; try again later."""


class LostLease(OnceError):
    """This caller was taken over by another one."""


class StoreUnavailable(OnceError):
    """The store could not be reached; nothing was sent (fail closed)."""


class NotExecuted(OnceError):
    """An earlier call failed without effect; the stored result says so."""


_ERRORS: dict[Status, type[OnceError]] = {
    Status.HELD: Held,
    Status.CONFLICT: Conflict,
    Status.IN_PROGRESS: InProgress,
    Status.LOST_LEASE: LostLease,
    Status.STORE_DOWN: StoreUnavailable,
    Status.FAILED: NotExecuted,
}


def once(
    store: Store,
    *,
    offers: str = "neither",
    key_argument: str | None = None,
    business_key: list[str] | None = None,
    read_back: Callable[[dict[str, Any]], Any] | None = None,
    not_executed: tuple[type[BaseException], ...] = (ValueError, TypeError),
    name: str | None = None,
    tenant: str = "default",
    config: ToolConfig | None = None,
    log: DecisionLog | None = None,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    flags: Flags | None = None,
) -> Callable[[F], F]:
    """Protect ``fn`` so each operation has at most one effect, or is held.

    ``offers`` is what the service gives: ``keys`` (it honours ``key_argument``),
    ``read_back`` (``read_back(arguments)`` returns the earlier result, or None), or
    ``neither``. ``business_key`` names the arguments that identify the operation;
    without it, all arguments do. ``read_back`` may be async for an async ``fn``.
    ``flags`` seeds known bugs; it exists for tests of the harness, never set it.
    """
    mode = Offers(offers)
    if mode is Offers.KEYS and not key_argument:
        raise ValueError("offers='keys' needs key_argument")
    if mode is Offers.READ_BACK and read_back is None:
        raise ValueError("offers='read_back' needs read_back")
    cfg = config or ToolConfig(mode)
    if cfg.offers is not mode:
        raise ValueError("config.offers differs from offers")
    decision_log = log or DecisionLog()

    def decorate(fn: F) -> F:
        tool = name or f"{fn.__module__}.{fn.__qualname__}"
        sig = inspect.signature(fn)

        def prepare(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[str, Operation]:
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            arguments = {k: v for k, v in bound.arguments.items() if k != key_argument}
            key = operation_key(
                tool, arguments, task=tenant, effect=tool,
                business_key=business_key, scope="tenant", tenant=tenant,
            )  # fmt: skip
            what = about(tool, arguments, business_key)
            return key, Operation(key, request_hash(tool, arguments), arguments, about=what)

        def payload(dk: str | None, a: dict[str, Any]) -> dict[str, Any]:
            return {**a, key_argument: dk} if key_argument and mode is Offers.KEYS else dict(a)

        def finish(result: Result, key: str, raised: list[BaseException]) -> Any:
            if result.status in (Status.SUCCESS, Status.REPLAYED):
                return result.response
            if result.status is Status.FAILED and raised:
                raise raised[-1]
            raise _ERRORS[result.status](result, key)

        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                key, op = prepare(args, kwargs)
                raised: list[BaseException] = []

                async def send(dk: str | None, a: dict[str, Any]) -> Outcome:
                    try:
                        return Outcome(Kind.SUCCESS, await fn(**payload(dk, a)))
                    except not_executed as exc:
                        raised.append(exc)
                        return Outcome(Kind.NOT_EXECUTED, reason=_why(exc))
                    except Exception as exc:
                        return Outcome(Kind.AMBIGUOUS, reason=_why(exc))

                async def reader(a: dict[str, Any]) -> Any:
                    assert read_back is not None
                    found = read_back(a)
                    return await found if inspect.isawaitable(found) else found

                runner = AsyncRunner(store, send, reader if read_back else None,
                                     decision_log, clock, flags or Flags())  # fmt: skip
                return finish(await runner.call(cfg, op), key, raised)

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            key, op = prepare(args, kwargs)
            raised: list[BaseException] = []

            def send(dk: str | None, a: dict[str, Any]) -> Outcome:
                try:
                    return Outcome(Kind.SUCCESS, fn(**payload(dk, a)))
                except not_executed as exc:
                    raised.append(exc)
                    return Outcome(Kind.NOT_EXECUTED, reason=_why(exc))
                except Exception as exc:
                    return Outcome(Kind.AMBIGUOUS, reason=_why(exc))

            runner = Runner(store, send, read_back, decision_log, clock, sleep, flags or Flags())
            return finish(runner.call(cfg, op), key, raised)

        return wrapper  # type: ignore[return-value]

    return decorate


def _why(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:200]
