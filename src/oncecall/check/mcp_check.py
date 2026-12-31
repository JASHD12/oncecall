"""``oncecall check``: does a retried call to an MCP write tool repeat its effect?

For each configured write tool the checker makes one call, treats the response as
lost, and calls again the way an MCP client must after a broken stream: a new
request with the same arguments. A probe reads the state before the call, after it
and after the retry. The retry repeated the effect if the state after the retry
differs from the state after the first call. If the tool takes an idempotency key,
a second round re-sends with the same key.

Then it waits and reads the state once more. An answer that changes with no call in
between (a time, a counter, a write in the background) cannot show what the retry did:
the verdict is ``error`` with a note, never ``repeats`` or ``safe``.

The checker needs no language model. It cannot invent valid arguments or see a
server's data, so both come from a config file; a tool without a probe gets the
verdict ``no_probe``, a round that does not apply (a same-key round for a tool without
a key argument) ``not_applicable``.

A run has one of four outcomes (:func:`outcome`), highest first: ``error`` (the run
could not execute), ``fail`` (a claim of safety was disproved or a key did not hold),
``inconclusive`` (a required round gave no evidence) and ``pass``.

Config (TOML)::

    [[tool]]
    name = "pay_invoice"
    arguments = { invoice_id = "inv-{tag}", amount_cents = 100, currency = "EUR" }
    key_argument = "idempotency_key"            # optional
    optional = true                              # optional: never makes a run inconclusive
    setup = ["printf x > {backend}/f-{tag}"]   # optional shell commands before a round
    setup_calls = [{ tool = "create", arguments = { ref = "f-{tag}" } }]  # optional tool calls
    [tool.probe]                                 # one probe kind:
    tool = "lookup"                              # a read tool (structured or text result)
    arguments = { tool = "pay_invoice", reference = "inv-{tag}" }
    # file = "truth.jsonl"; match = { reference = "inv-{tag}" }   (counts matching lines)
    # command = "git -C {backend} rev-list --all --count"          (standard output)

Delivery faults (``--fault``, Streamable HTTP only) need something between client
and server, so the checker starts the fault proxy in front of the URL and sends the
call under test through it; setup and probes go to the server directly:

- ``duplicate_delivery``: the call is delivered, then the same request (same
  JSON-RPC id) is delivered again.
- ``late_commit``: the client sees a time-out while its request is still in flight,
  calls again, and the first request reaches the server after the retry.

A probe reads the state after the first delivery and after the second; the verdicts
mean the same as above.

``{tag}`` is replaced by a fresh value in every round, so rounds do not interfere.
Without ``{tag}``, a suffix is appended to the value of ``reference_argument``
(default: the first argument) and to the same text in the probe. ``{backend}`` is
replaced by a directory the caller passes in (the audit's throwaway back end).
"""

from __future__ import annotations

import json
import subprocess
import time
import tomllib
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Any

import anyio
from mcp import Client, types
from mcp.shared.exceptions import MCPError

from oncecall.target import all_tools

ClientFactory = Callable[[], Client]
#: Arms a delivery fault in the proxy, or releases the held second delivery.
ProxyAction = Callable[[str], Awaitable[None]]
#: ``call_tool`` of a client, or something that stands in for it.
Caller = Callable[[str, dict[str, Any]], Awaitable[Any]]
DELIVERY_FAULTS = ("duplicate_delivery", "late_commit")


class Verdict(StrEnum):
    SAFE = "safe"  # the retry left the state as the first call left it
    REPEATS = "repeats"  # the retry changed the state again
    NO_EFFECT = "no_effect"  # the first call changed nothing: arguments or probe wrong
    NO_PROBE = "no_probe"  # nothing to observe the effect with
    NOT_APPLICABLE = "not_applicable"  # the round does not apply (e.g. no key argument)
    ERROR = "error"
    #: Before T182 ``no_probe`` and ``not_applicable`` were one verdict; stored audit
    #: rounds still hold it. New runs never produce it.
    NOT_CHECKED = "not_checked"


#: Verdicts that are evidence: the probe saw the first call's effect.
EVIDENCE = frozenset({Verdict.SAFE, Verdict.REPEATS})


class Outcome(StrEnum):
    """The result of a run; the exit code of ``oncecall check`` is :data:`EXIT_CODES`."""

    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"
    INCONCLUSIVE = "inconclusive"


EXIT_CODES = {Outcome.PASS: 0, Outcome.FAIL: 1, Outcome.ERROR: 2, Outcome.INCONCLUSIVE: 3}


class ConfigError(ValueError):
    """The config cannot be used; the run does not start."""


@dataclass
class ToolCase:
    name: str
    arguments: dict[str, Any]
    probe: dict[str, Any] | None = None
    key_argument: str | None = None
    reference_argument: str | None = None
    setup: list[str] = field(default_factory=list)
    #: Tool calls made before each round, e.g. creating the note a delete then removes.
    setup_calls: list[dict[str, Any]] = field(default_factory=list)
    #: Names a case when one tool is tested with different arguments.
    label: str | None = None
    #: An optional tool never makes a run inconclusive.
    optional: bool = False


@dataclass
class ToolReport:
    name: str
    keyless_retry: Verdict
    same_key_retry: Verdict
    hints: dict[str, Any]
    hint_false: bool
    notes: list[str] = field(default_factory=list)
    label: str | None = None
    #: Delivery-fault rounds: ``"<fault>"`` and ``"<fault>, same key"`` to a verdict.
    fault_rounds: dict[str, Verdict] = field(default_factory=dict)
    optional: bool = False

    @property
    def problem(self) -> bool:
        """A claim of safety that the test disproved, or a key that does not hold."""
        keyed = [v for k, v in self.fault_rounds.items() if k.endswith("same key")]
        return self.hint_false or self.same_key_retry is Verdict.REPEATS or Verdict.REPEATS in keyed

    def rounds(self) -> dict[str, Verdict]:
        """Every round by name, in the order of the report."""
        return {
            "retry, no key": self.keyless_retry,
            "retry, same key": self.same_key_retry,
            **self.fault_rounds,
        }

    def repeats_without_key(self) -> bool:
        return self.keyless_retry is Verdict.REPEATS or any(
            v is Verdict.REPEATS for k, v in self.fault_rounds.items() if not k.endswith("same key")
        )

    def missing_evidence(self) -> list[str]:
        """Required rounds that gave no evidence (empty for an optional tool)."""
        if self.optional:
            return []
        return [
            f"{self.label or self.name}: {name} ({v.value})"
            for name, v in self.rounds().items()
            if v is not Verdict.NOT_APPLICABLE and v not in EVIDENCE
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.name,
            "case": self.label or self.name,
            "keyless_retry": self.keyless_retry.value,
            "same_key_retry": self.same_key_retry.value,
            "hints": self.hints,
            "hint_false": self.hint_false,
            "optional": self.optional,
            "notes": self.notes,
            **(
                {"fault_rounds": {k: v.value for k, v in self.fault_rounds.items()}}
                if self.fault_rounds
                else {}
            ),
        }


def _substitute(value: Any, mapping: dict[str, str]) -> Any:
    """Replace ``{name}`` placeholders in every string inside ``value``."""
    if isinstance(value, str):
        for k, v in mapping.items():
            value = value.replace("{" + k + "}", v)
        return value
    if isinstance(value, list):
        return [_substitute(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, mapping) for k, v in value.items()}
    return value


def parse_cases(tools: list[dict[str, Any]], base: Path, backend: Path | None) -> list[ToolCase]:
    """Tool cases from parsed TOML; relative probe files resolve against ``base``.

    Raises :class:`ConfigError` for a config that cannot be run.
    """
    mapping = {"backend": str(backend)} if backend is not None else {}
    cases = []
    if not isinstance(tools, list) or not tools:
        raise ConfigError("the config has no [[tool]] entry")
    from oncecall.init import find_todos  # a draft from `oncecall init` (T172)

    todos = find_todos(tools)
    if todos:
        raise ConfigError("the config still has TODO (replace each): " + "; ".join(todos))
    for i, raw in enumerate(tools, 1):
        if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
            raise ConfigError(f"[[tool]] number {i} has no name")
        if not isinstance(raw.get("arguments", {}), dict):
            raise ConfigError(f"{raw['name']}: arguments must be a table")
        probe = raw.get("probe")
        if probe is not None and not (
            isinstance(probe, dict) and ({"tool", "file", "command"} & probe.keys())
        ):
            raise ConfigError(f"{raw['name']}: a probe needs tool, file or command")
        if not raw.get("arguments") and "{tag}" not in json.dumps(raw):
            raise ConfigError(f"{raw['name']}: needs arguments, or {{tag}} somewhere")
        t = _substitute(raw, mapping)
        probe = t.get("probe")
        if probe and "file" in probe:
            probe = {**probe, "file": str((base / probe["file"]).resolve())}
        cases.append(
            ToolCase(
                t["name"],
                dict(t.get("arguments", {})),
                probe,
                t.get("key_argument"),
                t.get("reference_argument"),
                list(t.get("setup", [])),
                list(t.get("setup_calls", [])),
                t.get("label"),
                bool(t.get("optional", False)),
            )
        )
    return cases


def load_config(path: Path, backend: Path | None = None) -> list[ToolCase]:
    """Tool cases from a TOML file; :class:`ConfigError` if it cannot be read or used."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path} is not valid TOML: {exc}") from exc
    return parse_cases(data.get("tool", []), path.parent, backend)


def outcome(reports: list[ToolReport], strict: bool = False) -> Outcome:
    """The run's outcome: fail before inconclusive before pass (``error`` is the caller's).

    Fail: a claim of safety disproved or a key that did not hold; with ``strict`` also a
    repeat without a key. Inconclusive: a required round of a tool not marked optional
    gave no evidence (``no_effect``, ``error``, ``no_probe``).
    """
    if any(r.problem or (strict and r.repeats_without_key()) for r in reports):
        return Outcome.FAIL
    if any(r.missing_evidence() for r in reports):
        return Outcome.INCONCLUSIVE
    return Outcome.PASS


def _uses_tag(case: ToolCase) -> bool:
    return "{tag}" in json.dumps([case.arguments, case.probe, case.setup, case.setup_calls])


def _fresh(
    case: ToolCase, tag: str
) -> tuple[dict[str, Any], dict[str, Any] | None, list[str], list[dict[str, Any]]]:
    """Arguments, probe and setup with a unique business reference for one round."""
    if _uses_tag(case):
        m = {"tag": tag}
        probe = _substitute(case.probe, m) if case.probe is not None else None
        setup = _substitute(case.setup, m)
        return _substitute(case.arguments, m), probe, setup, _substitute(case.setup_calls, m)
    ref_arg = case.reference_argument or next(iter(case.arguments))
    old = str(case.arguments[ref_arg])
    new = f"{old}-{tag}"
    args = {**case.arguments, ref_arg: new}
    probe = None
    if case.probe is not None:
        probe = json.loads(json.dumps(case.probe).replace(json.dumps(old), json.dumps(new)))
    return args, probe, list(case.setup), list(case.setup_calls)


class ProbeError(RuntimeError):
    pass


async def _snapshot(call: Caller, probe: dict[str, Any]) -> Any:
    """The state a probe sees: a count of matching lines, command output or a tool result.

    ``wait_seconds`` lets a server that writes in the background finish first.
    """
    if probe.get("wait_seconds"):
        await anyio.sleep(float(probe["wait_seconds"]))
    if "file" in probe:
        path = Path(probe["file"])
        if not path.exists():
            return 0
        match = probe.get("match", {})
        lines = path.read_text(encoding="utf-8").splitlines()
        return sum(
            1 for ln in lines if ln and all(json.loads(ln).get(k) == v for k, v in match.items())
        )
    if "command" in probe:
        done = subprocess.run(
            probe["command"], shell=True, capture_output=True, text=True, timeout=60
        )
        if done.returncode != 0:
            raise ProbeError(f"probe command failed: {done.stderr.strip()[:200]}")
        return done.stdout
    result = await call(probe["tool"], probe.get("arguments", {}))
    if result.is_error:
        if probe.get("error_is_state"):  # e.g. "not found" before the first call
            return {"error": _text(result)}
        raise ProbeError(f"probe {probe['tool']} failed")
    if result.structured_content is not None:
        return result.structured_content
    return [getattr(c, "text", repr(c)) for c in result.content]


def _run_setup(commands: list[str]) -> None:
    for cmd in commands:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise ProbeError(f"setup failed: {cmd}: {done.stderr.strip()[:200]}")


async def _prepare(
    call: Caller, case: ToolCase, key: str | None
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Fresh arguments and probe for one round, with its setup already run."""
    args, probe, setup, setup_calls = _fresh(case, uuid.uuid4().hex[:8])
    if probe is None:
        return args, None
    if key is not None and case.key_argument:
        args[case.key_argument] = key
    _run_setup(setup)
    for step in setup_calls:
        done = await call(step["tool"], step.get("arguments", {}))
        if done.is_error:
            raise ProbeError(f"setup call {step['tool']} failed: {_text(done)}")
    return args, probe


#: A little over a second, because many servers show times in whole seconds.
SETTLE_SECONDS = 1.1


@dataclass(frozen=True)
class Pause:
    """How long the checker waits before it reads the state once more."""

    minimum: float = field(default_factory=lambda: SETTLE_SECONDS)
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], Awaitable[None]] = anyio.sleep


@dataclass
class _Reads:
    """The state before the call, after it and after the retry, and the verdict."""

    call: Caller
    probe: dict[str, Any]
    pause: Pause
    seen: list[Any] = field(default_factory=list)
    times: list[float] = field(default_factory=list)

    async def take(self) -> None:
        self.seen.append(await _snapshot(self.call, self.probe))
        self.times.append(self.pause.clock())

    async def verdict(self) -> Verdict:
        before, first, second = self.seen
        if first == before:
            return Verdict.NO_EFFECT
        # Once more with no call in between, after at least the time between the last two
        # reads: what changes now was not changed by the retry.
        await self.pause.sleep(max(self.pause.minimum, self.times[2] - self.times[1]))
        await self.take()
        if self.seen[3] != second:
            raise ProbeError(MOVES)
        return Verdict.SAFE if second == first else Verdict.REPEATS


MOVES = (
    "the probe's answer changed again with no call in between, so it proves nothing: read "
    "only what the call changes (no time, no counter), or set wait_seconds if the server "
    "writes in the background"
)


async def _call_seen(client: Client, name: str, args: dict[str, Any]) -> str:
    """Call a tool and say what the caller saw, including a failure of the call itself."""
    try:
        result = await client.call_tool(name, args)
    except Exception as exc:  # a failed call is the thing under test
        return f"raised {type(exc).__name__}"
    return "tool error" if result.is_error else "success"


async def _delivery_round(
    direct: Client,
    proxied: Client,
    control: ProxyAction,
    case: ToolCase,
    key: str | None,
    fault: str,
    notes: list[str],
    pause: Pause,
) -> Verdict:
    """One round under a delivery fault; see the module docstring."""
    try:
        args, probe = await _prepare(direct.call_tool, case, key)
        if probe is None:
            return Verdict.NO_PROBE
        reads = _Reads(direct.call_tool, probe, pause)
        await reads.take()
        await control(f"arm:{fault}")
        seen = await _call_seen(proxied, case.name, args)
        if fault == "late_commit":
            notes.append(f"{fault}: the client saw {seen}, then called again")
            seen = await _call_seen(proxied, case.name, args)  # what a retrying client sends
        await reads.take()
        await control("release")  # the second delivery reaches the server
        await reads.take()
        verdict = await reads.verdict()
    except ProbeError as exc:
        notes.append(f"{fault}: {exc}")
        return Verdict.ERROR
    if seen != "success":
        notes.append(f"{fault}: the delivered call ended with {seen}")
    return verdict


async def checked_round(
    direct: Caller,
    case: ToolCase,
    key: str | None,
    notes: list[str],
    pause: Pause,
    through: Caller | None = None,
    alive: Callable[[], Awaitable[Any]] | None = None,
) -> Verdict:
    """One round: a call, its retry and the reads around them. ``through`` takes the two
    calls under test; setup and probes always go to the server directly.

    A retry refused with a JSON-RPC error is an answer like any other, so the probe decides,
    if ``alive`` (any request) shows that the server still answers. The error's code cannot
    show it: servers use -32000 for errors of their own, the client for a closed connection.
    A time-out is no answer, and ends the run."""
    call = through or direct
    try:
        args, probe = await _prepare(direct, case, key)
        if probe is None:
            return Verdict.NO_PROBE
        reads = _Reads(direct, probe, pause)
        await reads.take()
        first = await call(case.name, args)  # its response is treated as lost
        await reads.take()
        try:
            retry = await call(case.name, args)  # what a retrying client sends
            refused = _text(retry) if retry.is_error else None
        except MCPError as exc:
            if alive is None or exc.code == types.REQUEST_TIMEOUT:
                raise
            await alive()
            refused = str(exc)[:160]
        await reads.take()
        verdict = await reads.verdict()
    except ProbeError as exc:
        notes.append(str(exc))
        return Verdict.ERROR
    if first.is_error:
        notes.append(f"first call returned an error: {_text(first)}")
    if refused is not None and not first.is_error:
        notes.append(f"retry returned an error: {refused}")
    return verdict


def _text(result: Any) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)[:160]


async def check_tools(
    make_client: ClientFactory,
    cases: list[ToolCase],
    faults: tuple[str, ...] = (),
    make_proxied: ClientFactory | None = None,
    control: ProxyAction | None = None,
    pause: Pause | None = None,
) -> list[ToolReport]:
    """Run both rounds for every configured tool and compare with its hints.

    With ``faults``, ``make_proxied`` and ``control``, each tool also gets a keyless
    and, where it takes a key, a same-key round under every delivery fault.
    """
    for fault in faults:
        if fault not in DELIVERY_FAULTS:
            raise ValueError(f"unknown delivery fault {fault!r}")
    if faults and (make_proxied is None or control is None):
        raise ValueError("delivery faults need a proxied client and a proxy control")
    reports = []
    pause = pause or Pause()
    async with make_client() as client:
        listed = {t.name: t for t in await all_tools(client)}
        for case in cases:
            notes: list[str] = []
            tool = listed.get(case.name)
            if tool is None:
                reports.append(
                    ToolReport(
                        case.name,
                        Verdict.ERROR,
                        Verdict.ERROR,
                        {},
                        False,
                        ["tool not listed by the server"],
                    )
                )
                continue
            ann = tool.annotations
            hints = (
                {}
                if ann is None
                else {
                    "readOnlyHint": ann.read_only_hint,
                    "idempotentHint": ann.idempotent_hint,
                    "destructiveHint": ann.destructive_hint,
                }
            )
            alive = partial(all_tools, client)
            keyless = await checked_round(client.call_tool, case, None, notes, pause, None, alive)
            if case.key_argument:
                keyed = await checked_round(
                    client.call_tool, case, uuid.uuid4().hex, notes, pause, None, alive
                )
            else:
                keyed = Verdict.NOT_APPLICABLE
            rounds: dict[str, Verdict] = {}
            if faults and make_proxied is not None and control is not None:
                async with make_proxied() as proxied:
                    for fault in faults:
                        rounds[fault] = await _delivery_round(
                            client, proxied, control, case, None, fault, notes, pause
                        )
                        if case.key_argument:
                            rounds[f"{fault}, same key"] = await _delivery_round(
                                client,
                                proxied,
                                control,
                                case,
                                uuid.uuid4().hex,
                                fault,
                                notes,
                                pause,
                            )
            keyless_repeats = keyless is Verdict.REPEATS or any(
                v is Verdict.REPEATS for k, v in rounds.items() if not k.endswith("same key")
            )
            hint_false = keyless_repeats and bool(
                hints.get("idempotentHint") or hints.get("readOnlyHint")
            )
            if hint_false:
                notes.append("declares itself idempotent or read-only, but a retry repeated it")
            reports.append(
                ToolReport(case.name, keyless, keyed, hints, hint_false, notes,
                           fault_rounds=rounds)
            )  # fmt: skip
    for report, case in zip(reports, cases, strict=True):
        report.label = case.label
        report.optional = case.optional
    return reports


def format_reports(reports: list[ToolReport]) -> str:
    head = f"{'tool':<20}{'retry, no key':<16}{'retry, same key':<18}{'hints':<10}notes"
    lines = [head]
    for r in reports:
        hint = "FALSE" if r.hint_false else "ok"
        lines.append(
            f"{r.name:<20}{r.keyless_retry.value:<16}{r.same_key_retry.value:<18}{hint:<10}"
            + "; ".join(r.notes)
        )
    fault_lines = [
        f"{r.name:<20}{name:<34}{verdict.value}"
        for r in reports
        for name, verdict in r.fault_rounds.items()
    ]
    if fault_lines:
        lines += ["", f"{'tool':<20}{'delivery fault':<34}verdict", *fault_lines]
    return "\n".join(lines)
