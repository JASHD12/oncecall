#!/usr/bin/env python3
"""The README's terminal recording, made from a real run (T174); never edited by hand.

    uv run python scripts/record_terminal.py          # run the commands, write both files
    uv run python scripts/record_terminal.py --check  # fail if the files are stale

Runs each command in `COMMANDS` for real (the installed `oncecall` of this checkout),
keeps its output, and writes `docs/media/terminal.cast` (asciicast v2) and
`docs/media/terminal.svg`, an animated image GitHub shows in the README. The pace is
fixed (typing and line delays below), not the wall clock, so the same output gives the
same files; the only line that depends on the machine, the demo's run time, is shown
as measured. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAST = ROOT / "docs" / "media" / "terminal.cast"
SVG = ROOT / "docs" / "media" / "terminal.svg"
COMMANDS = [
    "oncecall demo",
    'oncecall check --preset payments --stdio "oncecall world --service payments --mode keys"',
]
WIDTH, HEIGHT = 92, 30
TYPE_S, AFTER_TYPE_S, LINE_S, AFTER_OUTPUT_S, END_S = 0.03, 0.5, 0.2, 3.0, 5.0
PROMPT = "$ "
TIMING = re.compile(r"\(ran in [\d.]+ s\)")


def run(command: str) -> str:
    """The command's output (stdout and stderr), as a person would see it."""
    env = dict(os.environ, NO_COLOR="1", COLUMNS=str(WIDTH))
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    done = subprocess.run(
        shlex.split(command), capture_output=True, text=True, env=env, cwd=ROOT, timeout=300
    )
    out = done.stdout + done.stderr
    lines = [ln for ln in out.splitlines() if "UV_NATIVE_TLS" not in ln]
    return "\n".join(lines).rstrip("\n")


def normal(text: str) -> str:
    """Output without the one machine-dependent detail, for comparisons."""
    return TIMING.sub("(ran in N s)", text)


def cast(outputs: list[str]) -> str:
    """asciicast v2 with a fixed pace: a header line, then one event per line."""
    header = {"version": 2, "width": WIDTH, "height": HEIGHT, "title": "oncecall"}
    events: list[list[object]] = []
    t = 0.5
    for command, output in zip(COMMANDS, outputs, strict=True):
        events.append([round(t, 3), "o", PROMPT])
        for ch in command:
            t += TYPE_S
            events.append([round(t, 3), "o", ch])
        t += AFTER_TYPE_S
        events.append([round(t, 3), "o", "\r\n"])
        for line in output.splitlines():
            t += LINE_S
            events.append([round(t, 3), "o", line + "\r\n"])
        t += AFTER_OUTPUT_S
    events.append([round(t + END_S, 3), "o", ""])
    return "\n".join(json.dumps(e) for e in [header, *events]) + "\n"


def screen(cast_text: str) -> tuple[list[tuple[str, float, float]], float, int, int]:
    """Lines of the final screen with the time each starts and is complete, and the end."""
    rows = cast_text.splitlines()
    header = json.loads(rows[0])
    lines: list[tuple[str, float, float]] = []
    current, start = "", 0.0
    end = 0.0
    for row in rows[1:]:
        t, _, text = json.loads(row)
        end = float(t)
        if not text:
            continue
        if current == "":
            start = float(t)
        if text.endswith("\r\n"):
            lines.append((current + text[:-2], start, float(t)))
            current = ""
        else:
            current += text
    return lines, end, int(header["width"]), int(header["height"])


def svg(cast_text: str) -> str:
    """An animated SVG of the cast: each line appears at its time; commands are typed."""
    lines, total, width, height = screen(cast_text)
    cw, lh, pad = 8.4, 17.0, 14.0
    w, h = width * cw + 2 * pad, height * lh + 2 * pad + 22
    css = [
        "text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',"
        "monospace;font-size:14px;fill:#d8dee9;white-space:pre}",
        ".p{fill:#a3be8c}",
    ]
    body = []
    for i, (text, start, done) in enumerate(lines):
        y = pad + 22 + (i + 1) * lh - 4
        a, b = 100 * start / total, 100 * done / total
        if text.startswith(PROMPT):
            # Typed: a clip that widens from the prompt to the whole command.
            css.append(
                f"@keyframes c{i}{{0%,{a:.3f}%{{width:0}}{b:.3f}%,100%{{width:{w:.0f}px}}}}"
                f"#k{i}{{animation:c{i} {total:.3f}s steps({max(len(text), 1)}) infinite}}"
            )
            body.append(
                f'<clipPath id="q{i}"><rect id="k{i}" x="0" y="{y - lh + 4:.1f}" width="0" '
                f'height="{lh:.1f}"/></clipPath>'
                f'<text x="{pad}" y="{y:.1f}" clip-path="url(#q{i})"><tspan class="p">$</tspan>'
                f"{html.escape(text[1:])}</text>"
            )
        else:
            css.append(
                f"@keyframes l{i}{{0%,{b - 0.001:.3f}%{{opacity:0}}{b:.3f}%,100%{{opacity:1}}}}"
                f".l{i}{{animation:l{i} {total:.3f}s step-end infinite;opacity:0}}"
            )
            body.append(f'<text class="l{i}" x="{pad}" y="{y:.1f}">{html.escape(text)}</text>')
    dots = "".join(
        f'<circle cx="{pad + 6 + 16 * k}" cy="{pad + 2}" r="5" fill="{c}"/>'
        for k, c in enumerate(("#bf616a", "#ebcb8b", "#a3be8c"))
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
        f'viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="A terminal: oncecall demo, '
        'then oncecall check against a simulated payments server">\n'
        f"<style>{''.join(css)}</style>\n"
        f'<rect width="100%" height="100%" rx="8" fill="#2e3440"/>{dots}\n'
        + "\n".join(body)
        + "\n</svg>\n"
    )


def outputs_of(cast_text: str) -> list[str]:
    """The output of each command, read back from a cast."""
    lines, _, _, _ = screen(cast_text)
    found: list[list[str]] = []
    for text, _, _ in lines:
        if text.startswith(PROMPT) and text[len(PROMPT) :] in COMMANDS:
            found.append([])
        elif found:
            found[-1].append(text)
    return ["\n".join(f) for f in found]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the files are stale")
    a = ap.parse_args(argv)
    fresh = [run(c) for c in COMMANDS]
    if a.check:
        stored = CAST.read_text(encoding="utf-8")
        same = [normal(x) for x in outputs_of(stored)] == [normal(x) for x in fresh]
        same = same and SVG.read_text(encoding="utf-8") == svg(stored)
        print("terminal recording: " + ("up to date" if same else "STALE (run the script)"))
        return 0 if same else 1
    text = cast(fresh)
    CAST.write_text(text, encoding="utf-8")
    SVG.write_text(svg(text), encoding="utf-8")
    print(f"wrote {CAST.relative_to(ROOT)} and {SVG.relative_to(ROOT)} ({screen(text)[1]:.1f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
