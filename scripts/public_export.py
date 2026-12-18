"""Build the public copy of this repository (docs/HANDOVER.md, M11).

    uv run python scripts/public_export.py --out DIR            # export and check
    uv run python scripts/public_export.py --out DIR --final    # also the owner's parts

Copies the tracked files into DIR (a new directory outside the repository), hides the
projects that may not be named yet (`audit/disclosure.toml`, rules in
`audit/export.toml`), writes `DIR/../<name>-report.md` with every file left out and every
line changed, and runs the publication check (`scripts/publish_check.py`) on the result.
It exits 1 if anything that may not be public is left. With `--final` the owner's parts
(`CITATION.cff`, the README section) must be written too; without it they are listed
in the report only. Nothing is pushed: the owner reads the report first (H16).
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RULES = "audit/export.toml"
LIBRARIES = "audit/results/libraries.json"
WITHHELD = "withheld until the maintainers have had 14 days (plan rule 9)"


def _publish_check() -> Any:
    spec = importlib.util.spec_from_file_location(
        "publish_check", ROOT / "scripts/publish_check.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publish_check"] = mod
    spec.loader.exec_module(mod)
    return mod


pc = _publish_check()


def library_labels(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Same letters as ``oncecall.site.library_names`` (kept in step by a test)."""
    names: dict[str, str] = {}
    for r in rows:
        if not r["adapter"].startswith("reference"):
            names.setdefault(r["adapter"], f"library {chr(ord('A') + len(names))}")
    return names


@dataclass
class Hidden:
    """A project that may not be named yet."""

    name: str
    spellings: list[str]
    label: str
    details: list[str] = field(default_factory=list)


@dataclass
class Report:
    left_out: list[str] = field(default_factory=list)
    changed: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    owner: list[str] = field(default_factory=list)
    allowed: list[str] = field(default_factory=list)

    def markdown(self, hidden: list[Hidden]) -> str:
        out = ["# Public export report", ""]
        out += ["Hidden projects (label in the public copy):", ""]
        out += [f"- {h.name}: {h.label}" for h in hidden] or ["- none"]
        out += ["", f"Files left out ({len(self.left_out)}):", ""]
        out += [f"- `{p}`" for p in self.left_out] or ["- none"]
        out += ["", f"Files changed ({len(self.changed)}):", ""]
        for path, lines in sorted(self.changed.items()):
            out += [f"### `{path}`", ""]
            for old, new in lines:
                out += ["```diff", f"- {old}", f"+ {new}", "```"]
            out.append("")
        out += ["## Identifying details (reading pass, T101)", "",
                "Every changed line is above. Read each one, and every mention of the",
                "labels, for details that would identify a project without its name",
                "(versions, quoted README text, API names, dates). Fix them through",
                f"`{RULES}`, never in the private files.", ""]  # fmt: skip
        out += ["Detail terms allowed in one file by a listed exception (read these too):", ""]
        out += [f"- {a}" for a in self.allowed] or ["- none"]
        out.append("")
        out += ["## Check of the exported tree", ""]
        out += [f"- {p}" for p in self.problems] or ["- nothing may-not-be-public left"]
        out += ["", "Owner's parts still open (needed before the first push):", ""]
        out += [f"- {p}" for p in self.owner] or ["- none"]
        return "\n".join(out) + "\n"


def hidden_projects(root: Path, today: dt.date) -> list[Hidden]:
    projects = pc.load_projects(root)
    blocked = pc.blocked_names(projects, today)
    rules = tomllib.loads((root / RULES).read_text(encoding="utf-8"))
    rows = json.loads((root / LIBRARIES).read_text(encoding="utf-8"))
    labels = library_labels(rows)
    details = {d["project"]: list(d["terms"]) for d in rules.get("details", [])}
    out = []
    for p in projects:
        spellings = [str(n) for n in p.get("names", []) if str(n).lower() in blocked]
        if not spellings:
            continue
        label = next((v for k, v in labels.items() if k.split()[0].lower() in
                      [s.lower() for s in spellings]), f"project {len(out) + 1}")  # fmt: skip
        out.append(Hidden(str(p["name"]), spellings, label, details.get(str(p["name"]), [])))
    return out


def _name_pattern(spellings: list[str]) -> re.Pattern[str]:
    alt = "|".join(re.escape(s) for s in sorted(spellings, key=len, reverse=True))
    return re.compile(rf"(?:{alt})(?:\s+v?\d+(?:\.\d+)+)?(?:\s+\((?:Apache-2\.0|MIT)\))?", re.I)


def _url_pattern(spellings: list[str]) -> re.Pattern[str]:
    alt = "|".join(re.escape(s) for s in spellings)
    return re.compile(rf"https?://[^\s)>\]|]*(?:{alt})[^\s)>\]|]*", re.I)


def rewrite_text(text: str, hidden: list[Hidden], rules: dict[str, Any]) -> str:
    """The public version of one text file."""
    by_name = {h.name: h for h in hidden}
    lines = text.split("\n")
    for sub in rules.get("sub", []):
        h = by_name.get(sub["project"])
        if h is None:
            continue
        rx = re.compile(sub["match"])
        repl = sub["text"].replace("{label}", h.label)
        lines = [rx.sub(repl, line) for line in lines]
    for bullet in rules.get("bullet", []):
        h = by_name.get(bullet["project"])
        if h is None:
            continue
        start = re.compile(r"^- \*\*(?:" + "|".join(re.escape(s) for s in h.spellings) + ")", re.I)
        out: list[str] = []
        i = 0
        while i < len(lines):
            if start.match(lines[i]):
                out += bullet["text"].replace("{label}", h.label).split("\n")
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip():
                    i += 1
                continue
            out.append(lines[i])
            i += 1
        lines = out
    text = "\n".join(lines)
    for h in hidden:
        text = _url_pattern(h.spellings).sub("(link withheld)", text)

        def label(m: re.Match[str], h: Hidden = h) -> str:
            # In a fixed-width table (two spaces follow), keep the column width.
            after = m.string[m.end() : m.end() + 2]
            return h.label.ljust(len(m.group(0))) if after == "  " else h.label

        text = _name_pattern(h.spellings).sub(label, text)
    return text


def rewrite_libraries(rows: list[dict[str, Any]], hidden: list[Hidden]) -> list[dict[str, Any]]:
    """Library results: a hidden project's rows get its label, and their setting notes
    and error texts (which quote the library's API) are withheld."""
    rx = [(_name_pattern(h.spellings), h) for h in hidden]
    out = []
    for r in rows:
        h = next((h for p, h in rx if p.fullmatch(r["adapter"])), None)
        if h is None:
            out.append(r)
            continue
        calls = [c if not c.startswith("refused") else f"refused: {WITHHELD}" for c in r["calls"]]
        out.append({**r, "adapter": h.label, "calls": calls,
                    "setting_note": f"settings {WITHHELD}"})  # fmt: skip
    return out


def rewrite_disclosure(text: str, hidden: list[Hidden]) -> str:
    """`audit/disclosure.toml` without the hidden projects' entries."""
    names = {h.name for h in hidden}
    blocks = re.split(r"\n(?=\[\[project\]\])", text)
    keep = [b for b in blocks if not any(f'name = "{n}"' in b for n in names)]
    return "\n".join(keep)


def export(root: Path, out: Path, today: dt.date, final: bool = False) -> Report:
    if out.exists():
        raise SystemExit(f"{out} exists; give a new directory")
    if out.resolve().is_relative_to(root.resolve()):
        raise SystemExit("the export must go outside the repository")
    rules = tomllib.loads((root / RULES).read_text(encoding="utf-8"))
    hidden = hidden_projects(root, today)
    names = {h.name for h in hidden}
    leave = set(rules.get("exclude", []))
    for e in rules.get("exclude_while_blocked", []):
        if e["project"] in names:
            leave |= set(e["paths"])
    folders = tuple(f"{d.rstrip('/')}/" for d in rules.get("exclude_dirs", []))
    rep = Report()
    out.mkdir(parents=True)
    for rel in pc.tracked_files(root):
        src = root / rel
        if folders and rel.startswith(folders):
            leave.add(rel)
        if rel in leave or not src.exists():
            if rel in leave:
                rep.left_out.append(rel)
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel == LIBRARIES:
            rows = json.loads(src.read_text(encoding="utf-8"))
            new = json.dumps(rewrite_libraries(rows, hidden), indent=1, ensure_ascii=False)
            dst.write_text(new + "\n", encoding="utf-8")
            if new + "\n" != src.read_text(encoding="utf-8"):
                rep.changed[rel] = [("(library rows)", "(hidden projects' rows relabelled)")]
            continue
        try:
            text = src.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy2(src, dst)
            continue
        if rel == "audit/disclosure.toml":
            new = rewrite_disclosure(text, hidden)
        elif rel in pc.SKIP_SCAN:
            new = text
        else:
            new = rewrite_text(text, hidden, rules)
        dst.write_text(new, encoding="utf-8")
        shutil.copymode(src, dst)
        if new != text:
            rep.changed[rel] = _diff(text, new)
    _git_index(out)
    _check(out, root, hidden, today, rep, final)
    return rep


def _diff(old: str, new: str) -> list[tuple[str, str]]:
    """Changed lines as (removed, added) pairs; a block that grew or shrank is shown as
    one pair of joined lines."""
    pairs: list[tuple[str, str]] = []
    a, b = old.split("\n"), new.split("\n")
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if i2 - i1 == j2 - j1:
            pairs += list(zip(a[i1:i2], b[j1:j2], strict=True))
        else:
            pairs.append(("\n- ".join(a[i1:i2]), "\n+ ".join(b[j1:j2])))
    return pairs


def _scan_archives(out: Path, names: dict[str, str]) -> list[Any]:
    """Hidden names inside archives (the export copies them unchanged)."""
    problems = []
    for rel in pc.tracked_files(out):
        if not rel.endswith(".tar.gz"):
            continue
        with tarfile.open(out / rel) as tar:
            for member in tar.getmembers():
                f = tar.extractfile(member) if member.isfile() else None
                text = member.name + (f.read().decode("utf-8", "replace") if f else "")
                found = pc.scan_text(f"{rel}:{member.name}", text.lower(), names)
                problems += [p for p in found if p.kind == "name"]
    return problems


def _git_index(out: Path) -> None:
    """A git index in the export, so the publication check sees its files as tracked."""
    run = {"cwd": out, "capture_output": True, "check": True}
    subprocess.run(["git", "init", "-q", "-b", "main"], **run)  # type: ignore[call-overload]
    subprocess.run(["git", "add", "-A"], **run)  # type: ignore[call-overload]


def _check(
    out: Path, root: Path, hidden: list[Hidden], today: dt.date, rep: Report, final: bool
) -> None:
    names: dict[str, str] = {}
    for h in hidden:
        for s in h.spellings:
            names[s.lower()] = f"{h.name}: hidden project named in the export"
    problems = pc.check_files(out) + pc.scan_tree(out, names)
    problems += pc.scan_tree(out, pc.blocked_names(pc.load_projects(root), today))
    problems += _scan_archives(out, names)
    rules = tomllib.loads((root / RULES).read_text(encoding="utf-8"))
    allowed = {(a["file"], a["term"]): a["reason"] for a in rules.get("details_allowed", [])}
    for rel in pc.tracked_files(out):
        if rel in pc.SKIP_SCAN:
            continue
        try:
            text = (out / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for h in hidden:
            for term in h.details:
                if term not in text:
                    continue
                if (rel, term) in allowed:
                    rep.allowed.append(f"{rel}: {term!r} ({allowed[(rel, term)]})")
                else:
                    problems.append(pc.Problem("detail", rel, f"{h.name}: {term!r}"))
    for p in dict.fromkeys(problems):
        (rep.owner if p.kind == "owner" and not final else rep.problems).append(str(p))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True, help="new directory for the copy")
    ap.add_argument("--today", type=dt.date.fromisoformat, help="date to check against")
    ap.add_argument("--final", action="store_true", help="the owner's parts must be done")
    args = ap.parse_args()
    today = args.today or dt.date.today()
    rep = export(ROOT, args.out, today, args.final)
    report = args.out.parent / f"{args.out.name}-report.md"
    report.write_text(rep.markdown(hidden_projects(ROOT, today)), encoding="utf-8")
    print(f"exported {args.out}; left out {len(rep.left_out)}, changed {len(rep.changed)}")
    print(f"report: {report}")
    for p in rep.problems:
        print(p)
    ok = not rep.problems
    print(f"public-export: {'READY' if ok else 'NOT READY'} (owner parts open: {len(rep.owner)})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
