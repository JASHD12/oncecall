"""What a server's answer proves: the rules behind "conclude only what is known".

An error answer never proves that nothing happened; only the texts named in
``rejected_text`` do. A look-up decides by its shape where that is plain (a list, a
number, null, true or false, or an object with one list or count) and otherwise by the
templates ``found_text`` and ``not_found_text``.
"""

from __future__ import annotations

import json
import re
from typing import Any

import mcp_types as types

from oncecall.core.protocol import Unclear

_FIELD = re.compile(r"\{(\w+)\}")
_COUNT = re.compile(r"(?i)^(n|count|total|.*_count|.*Count|total_.*|num_.*)$")
_ERROR = re.compile(r"(?i)^(error|errors|exception)$")


def matches(template: str, text: str, arguments: dict[str, Any]) -> bool:
    """Compare the whole text, ignoring case. ``*`` is any text, ``{name}`` an argument
    of the call; a template that names a missing argument matches nothing."""
    pattern = ""
    for part in re.split(r"(\*|\{\w+\})", template.strip()):
        field = _FIELD.fullmatch(part)
        if field:
            if field[1] not in arguments:
                return False
            pattern += re.escape(str(arguments[field[1]]))
        else:
            pattern += ".*" if part == "*" else re.escape(part)
    return re.fullmatch(pattern, text.strip(), re.IGNORECASE | re.DOTALL) is not None


def any_match(templates: list[str], text: str, arguments: dict[str, Any]) -> bool:
    return any(matches(t, text, arguments) for t in templates)


def fill(value: Any, arguments: dict[str, Any]) -> Any:
    """Fill ``{name}`` in a look-up argument. A value that is only ``{name}`` keeps the
    argument's type, so a number stays a number."""
    if not isinstance(value, str):
        return value
    whole = _FIELD.fullmatch(value)
    return arguments[whole[1]] if whole else value.format(**arguments)


def text_of(result: types.CallToolResult) -> str:
    """The text of an answer; its structured content if it has no text."""
    texts = [t for c in result.content if (t := getattr(c, "text", None)) is not None]
    if not texts and result.structured_content is not None:
        return json.dumps(result.structured_content, ensure_ascii=False)
    return "\n".join(texts)


def _shape(result: types.CallToolResult) -> bool | None:
    """True: something was found. False: nothing. None: the shape does not say."""
    data = result.structured_content
    if data is None:
        if not result.content:  # an empty list, from servers without structured content
            return False
        try:
            data = json.loads(text_of(result))
        except ValueError:
            return None
        if isinstance(data, str):
            return None
    elif isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    if data is None or isinstance(data, bool | int | float | list):
        return bool(data)
    if not isinstance(data, dict):
        return None
    if any(_ERROR.match(k) and v for k, v in data.items()):
        return None
    if any(data.get(k) is False for k in ("ok", "success")):
        return None
    lists = [v for k, v in data.items() if isinstance(v, list) and not _ERROR.match(k)]
    counts = [
        v
        for k, v in data.items()
        if isinstance(v, int | float) and not isinstance(v, bool) and _COUNT.match(k)
    ]
    signs = {bool(v) for v in lists + counts}
    if len(lists) > 1 or len(counts) > 1 or len(signs) != 1:
        return None
    return signs.pop()


def look_up(
    result: types.CallToolResult,
    arguments: dict[str, Any],
    found_text: list[str],
    not_found_text: list[str],
) -> bool | Unclear:
    """Whether a look-up shows the effect. A template replaces the shape for its side:
    with ``found_text`` set, only a matching text counts as found."""
    text = text_of(result)
    if result.is_error:
        return Unclear(f"the look-up answered with an error: {text}"[:200], failed=True)
    yes = any_match(found_text, text, arguments)
    no = any_match(not_found_text, text, arguments)
    if yes != no:
        return yes
    shape = _shape(result)
    if yes or shape is None or (found_text if shape else not_found_text):
        return Unclear(f"cannot tell from {text!r}"[:200])
    return shape


def argument_problem(schema: Any, arguments: dict[str, Any]) -> str | None:
    """Why the arguments do not match a tool's input schema, or None. A schema that
    cannot be used is skipped: it must not block the call."""
    import jsonschema  # type: ignore[import-untyped]
    from referencing import Registry

    if not isinstance(schema, dict):
        return None
    try:
        validator = jsonschema.validators.validator_for(
            schema, default=jsonschema.Draft202012Validator
        )
        validator.check_schema(schema)
        # An empty registry: a schema never makes the proxy fetch anything.
        checker = validator(schema, registry=Registry())
        error = jsonschema.exceptions.best_match(checker.iter_errors(arguments))
    except Exception:
        return None
    if error is None:
        return None
    where = ".".join(str(p) for p in error.absolute_path)
    return f"{where}: {error.message}"[:300] if where else str(error.message)[:300]
