"""``oncecall init``: a draft ``oncecall.toml`` from a server's tool list (T172).

It connects, lets the client initialise, calls ``tools/list`` and nothing else: no tool
is ever called. From the list it writes one ``[[tool]]`` per tool that is not marked
read-only, with

- arguments from the input schema: every required property, with a placeholder of its
  type, and ``{tag}`` in the first identifier-like text field, so each round of
  ``check`` uses a fresh business reference;
- ``key_argument`` when a property looks like an idempotency key;
- a probe proposed by pairing names: a read tool on the same thing (``create_order``
  and ``get_order``, ``write_file`` and ``read_file``), or a lookup tool that takes the
  tool's name and a reference;
- ``TODO`` where no probe or value can be proposed. ``check`` refuses a config that
  still holds one (exit 2) and lists them.

A tool whose name reads like a read (``get_...``, ``list_...``) but is not marked
read-only is written commented out. The result is a draft: a person reads it, and
runs ``check`` against a test instance only, since ``check`` really calls write tools.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from mcp import Client

from oncecall.target import all_tools

TODO = "TODO"
READ_VERBS = frozenset(
    {"get", "read", "fetch", "find", "lookup", "show", "describe", "list", "search", "query",
     "view", "retrieve", "status", "check", "count", "info", "inspect", "load", "head", "peek"}
)  # fmt: skip
#: Read verbs ranked: a probe that reads one thing beats one that lists many.
READ_RANK = ("get", "read", "fetch", "lookup", "show", "describe", "view", "retrieve", "find",
             "status", "info", "inspect", "load", "query", "search", "list", "count")  # fmt: skip
#: Verbs whose effect needs the thing to exist first (a setup call creates it).
NEEDS_EXISTING = frozenset({"delete", "remove", "cancel", "drop", "archive", "close", "revoke"})
_IDEM_KEY = re.compile(
    r"idempoten|^(request|operation|dedup(lication)?|client)_?(id|key|token)$", re.I
)
_IDENTIFIER = re.compile(
    r"(^|_)(id|ref|reference|key|name|slug|path|title|uri|url|file|filename|label|"
    r"handle|code|number)$|[a-z](Id|Ref|Name|Path|Key)$",
    re.I,
)

HEADER = """\
# Draft written by `oncecall init` from the server's tool list ({source}).
# No tool was called. Read every entry before you run it:
#
#   USE A TEST INSTANCE. `oncecall check` really calls each write tool below, twice
#   per round, with these arguments. Never point it at a server with real data.
#
# Placeholders: "{{tag}}" becomes a fresh value in every round. Replace each "TODO"
# (`oncecall check` refuses the file while one is left) and adjust values the server
# would reject. Reference: `oncecall check --help` and the README, "Checking an MCP
# server".
"""


@dataclass
class ToolInfo:
    """What ``tools/list`` says about one tool."""

    name: str
    read_only: bool | None
    schema: dict[str, Any]
    description: str = ""

    @classmethod
    def from_listed(cls, tool: Any) -> ToolInfo:
        ann = getattr(tool, "annotations", None)
        read_only = getattr(ann, "read_only_hint", None) if ann is not None else None
        schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
        return cls(tool.name, read_only, dict(schema), (tool.description or "")[:200])

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "read_only": self.read_only, "schema": self.schema,
                "description": self.description}  # fmt: skip

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ToolInfo:
        return cls(d["name"], d.get("read_only"), d.get("schema", {}), d.get("description", ""))


@dataclass
class Draft:
    """One proposed ``[[tool]]`` entry."""

    name: str
    arguments: dict[str, Any]
    key_argument: str | None = None
    probe: dict[str, Any] | None = None
    setup_calls: list[dict[str, Any]] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    disabled: bool = False  # written commented out

    def todos(self) -> list[str]:
        return [f"{self.name}: {p}" for p in _todo_paths(self.as_table())]

    def as_table(self) -> dict[str, Any]:
        table: dict[str, Any] = {"name": self.name, "arguments": self.arguments}
        if self.key_argument:
            table["key_argument"] = self.key_argument
        if self.setup_calls:
            table["setup_calls"] = self.setup_calls
        if self.probe is not None:
            table["probe"] = self.probe
        return table


def _todo_paths(value: Any, path: str = "") -> list[str]:
    if isinstance(value, str):
        return [path or "value"] if TODO in value else []
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _todo_paths(v, f"{path}.{k}".strip("."))]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in _todo_paths(v, f"{path}[{i}]")]
    return []


def find_todos(tools: list[dict[str, Any]]) -> list[str]:
    """Every place in a parsed config that still says TODO."""
    return [
        f"{t.get('name', f'tool {i}')}: {p}"
        for i, t in enumerate(tools, 1)
        for p in _todo_paths({k: v for k, v in t.items() if k != "name"})
    ]


def words(name: str) -> list[str]:
    """``createOrder``, ``create_order`` and ``create-order`` all give create, order."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w.lower() for w in re.split(r"[\s_.\-]+", spaced) if w]


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _noun(name: str) -> tuple[str, ...]:
    w = words(name)
    return tuple(_singular(x) for x in w[1:]) if len(w) > 1 else ()


def _verb(name: str) -> str:
    w = words(name)
    return w[0] if w else ""


def looks_read(tool: ToolInfo) -> bool:
    return _verb(tool.name) in READ_VERBS


def _properties(schema: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    props = schema.get("properties") or {}
    required = [r for r in schema.get("required") or [] if r in props]
    return props, required


def _placeholder(name: str, spec: dict[str, Any]) -> Any:
    """A value of the property's type; TODO when the type cannot be told."""
    if "default" in spec and spec["default"] is not None:
        return spec["default"]
    if spec.get("enum"):
        return spec["enum"][0]
    if "const" in spec:
        return spec["const"]
    kind = spec.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), None)
    if kind is None:
        for alt in spec.get("anyOf") or spec.get("oneOf") or []:
            if isinstance(alt, dict) and alt.get("type") not in (None, "null"):
                return _placeholder(name, alt)
        return f"{TODO}: a value for {name}"
    if kind == "string":
        fmt = spec.get("format")
        if fmt == "email" or "email" in name.lower():
            return "oncecall-test@example.org"
        if fmt in ("uri", "url") or name.lower().endswith(("url", "uri")):
            return "https://example.org/oncecall-test"
        if fmt == "date":
            return "2026-01-01"
        if fmt == "date-time":
            return "2026-01-01T00:00:00Z"
        return "oncecall-test"
    if kind == "integer":
        return int(spec.get("minimum", 1) or 1)
    if kind == "number":
        return float(spec.get("minimum", 1) or 1)
    if kind == "boolean":
        return False
    if kind == "array":
        return []
    if kind == "object":
        return {}
    return f"{TODO}: a value for {name}"


def _is_text(spec: dict[str, Any]) -> bool:
    kind = spec.get("type")
    kinds = kind if isinstance(kind, list) else [kind]
    return "string" in kinds and not spec.get("enum") and spec.get("format") not in (
        "email", "uri", "url", "date", "date-time")  # fmt: skip


def _arguments(tool: ToolInfo) -> tuple[dict[str, Any], str | None, str | None]:
    """Arguments, the field that carries ``{tag}``, and the idempotency-key argument."""
    props, required = _properties(tool.schema)
    key = next((p for p in props if _IDEM_KEY.search(p)), None)
    args: dict[str, Any] = {}
    for name in required:
        if name != key:
            args[name] = _placeholder(name, props[name])
    texts = [n for n in args if _is_text(props[n])]
    tagged = next((n for n in texts if _IDENTIFIER.search(n)), texts[0] if texts else None)
    if tagged is not None:
        args[tagged] = "oncecall-{tag}"
    return args, tagged, key


def _probe_score(write: ToolInfo, read: ToolInfo) -> int:
    """Higher is a better probe; 0 means no pairing."""
    wn, rn = _noun(write.name), _noun(read.name)
    props, _ = _properties(read.schema)
    verb = _verb(read.name)
    rank = len(READ_RANK) - READ_RANK.index(verb) if verb in READ_RANK else int(looks_read(read))
    if wn and wn == rn and rank:
        return 300 + rank
    if "tool" in props and rank:  # a lookup by tool name and reference
        return 200 + rank
    if wn and rn and set(wn) & set(rn) and rank:
        return 100 + rank
    return 0


def _probe(
    write: ToolInfo, args: dict[str, Any], tagged: str | None, reads: Sequence[ToolInfo]
) -> dict[str, Any]:
    scored = sorted(((_probe_score(write, r), r.name, r) for r in reads), reverse=True)
    if not scored or scored[0][0] == 0:
        return {"tool": f"{TODO}: a read tool that shows the effect of {write.name}"}
    read = scored[0][2]
    _, required = _properties(read.schema)
    pargs: dict[str, Any] = {}
    for name in required:
        if name == "tool":
            pargs[name] = write.name
        elif name in args:
            pargs[name] = args[name]
        elif tagged is not None and _IDENTIFIER.search(name):
            pargs[name] = args[tagged]
        else:
            pargs[name] = f"{TODO}: a value for {name}"
    return {"tool": read.name, "arguments": pargs}


def plan(tools: Sequence[ToolInfo]) -> list[Draft]:
    """The draft entries, one per tool not marked read-only, in the server's order."""
    reads = [t for t in tools if t.read_only is True or (t.read_only is None and looks_read(t))]
    drafts = []
    for tool in tools:
        if tool.read_only is True:
            continue
        args, tagged, key = _arguments(tool)
        d = Draft(tool.name, args, key)
        if tool.read_only is None and looks_read(tool):
            d.disabled = True
            d.comments.append("its name reads like a read tool, but it is not marked read-only")
        if tagged is None:
            d.arguments["oncecall_note"] = (
                f"{TODO}: no text argument to make rounds unique; put {{tag}} in one"
            )
        d.probe = _probe(tool, args, tagged, [r for r in reads if r.name != tool.name])
        if _verb(tool.name) in NEEDS_EXISTING:
            d.setup_calls = [{"tool": f"{TODO}: a tool that creates what {tool.name} removes"}]
            d.comments.append("the effect needs something to remove: create it in setup_calls")
        if not tool.schema.get("properties"):
            d.comments.append("the input schema lists no properties")
        drafts.append(d)
    return drafts


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return json.dumps(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        if not value:
            return "{}"
        inner = ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items())
        return "{ " + inner + " }"
    if value is None:
        return '""'
    return json.dumps(str(value))


def _toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key)


def render(drafts: Sequence[Draft], source: str) -> str:
    """The draft config as TOML text."""
    out = [HEADER.format(source=source)]
    if not drafts:
        out.append("# The server lists no tool that is not marked read-only: nothing to check.\n")
    for d in drafts:
        block = ["[[tool]]", f"name = {_toml_value(d.name)}",
                 f"arguments = {_toml_value(d.arguments)}"]  # fmt: skip
        if d.key_argument:
            block.append(f"key_argument = {_toml_value(d.key_argument)}")
        if d.setup_calls:
            block.append(f"setup_calls = {_toml_value(d.setup_calls)}")
        if d.probe is not None:
            block += ["[tool.probe]", f"tool = {_toml_value(d.probe['tool'])}"]
            if "arguments" in d.probe:
                block.append(f"arguments = {_toml_value(d.probe['arguments'])}")
        notes = [f"# {c}" for c in d.comments]
        if d.disabled:
            block = [f"# {line}" for line in block]
        out.append("\n".join([*notes, *block]) + "\n")
    return "\n".join(out)


async def list_tools(make_client: Callable[[], Client]) -> list[ToolInfo]:
    """``initialize`` and ``tools/list``; never a tool call."""
    async with make_client() as client:
        return [ToolInfo.from_listed(t) for t in await all_tools(client)]
