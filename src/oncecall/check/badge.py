"""A badge for a check run, made from its JSON document (T176).

The badge states what the run saw, never that a server is safe: "1 of 2 repeat" (how
many retry rounds with evidence repeated the effect), or "inconclusive" or "error" in
grey. Red when the run failed, amber when a retry repeated without failing the run (a
keyless retry, outside ``--strict``), green when none repeated.
"""

from __future__ import annotations

import html
from typing import Any

#: Verdicts that are evidence: the probe saw the effect of the first call.
_EVIDENCE = {"safe", "repeats"}
COLOURS = {"red": "#e05d44", "amber": "#dfb317", "green": "#44cc11", "grey": "#9f9f9f"}
LABEL = "oncecall check"


def _verdicts(report: dict[str, Any]) -> list[str]:
    rounds = [report["keyless_retry"], report["same_key_retry"]]
    return rounds + list(report.get("fault_rounds", {}).values())


def message(doc: dict[str, Any]) -> tuple[str, str]:
    """The badge's text and colour name for a document of ``check --json``."""
    result = doc["result"]
    if result in ("inconclusive", "error"):
        return result, "grey"
    verdicts = [v for r in doc["reports"] for v in _verdicts(r)]
    seen = [v for v in verdicts if v in _EVIDENCE]
    repeats = sum(1 for v in seen if v == "repeats")
    text = f"{repeats} of {len(seen)} repeat"
    if result == "fail":
        return text, "red"
    return text, "amber" if repeats else "green"


def _width(text: str) -> int:
    """An estimate of the text's width at 11 px Verdana, as flat badges are drawn."""
    return int(sum(7.0 if c.isupper() or c in "mw" else 6.1 for c in text)) + 10


def svg(doc: dict[str, Any]) -> str:
    """The badge as a flat SVG (no outside service)."""
    text, colour = message(doc)
    lw, mw = _width(LABEL), _width(text)
    w = lw + mw
    title = html.escape(f"{LABEL}: {text} (result {doc['result']})")
    label, value = html.escape(LABEL), html.escape(text)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" role="img" '
        f'aria-label="{title}"><title>{title}</title>'
        f'<rect width="{lw}" height="20" fill="#555"/>'
        f'<rect x="{lw}" width="{mw}" height="20" fill="{COLOURS[colour]}"/>'
        '<g fill="#fff" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{lw / 2:.1f}" y="14" text-anchor="middle">{label}</text>'
        f'<text x="{lw + mw / 2:.1f}" y="14" text-anchor="middle">{value}</text>'
        "</g></svg>\n"
    )
