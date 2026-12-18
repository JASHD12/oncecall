"""Is the repository ready to be made public (owner item H11)?

    uv run python scripts/publish_check.py            # exit 1 if anything blocks
    uv run python scripts/publish_check.py --report   # print the same, always exit 0

Checks every tracked file (and, with full history, every past commit) for:
- names of projects with an unreported finding, or reported less than 14 days ago
  (plan rule 9; `audit/disclosure.toml`);
- secrets (API keys, tokens, private keys), also inside the stored replication traces;
- e-mail addresses other than placeholders and the commit co-author address;
- absolute paths of a developer machine;
- the files a public repository needs (licence, security policy, contributing guide,
  citation) and the README's "How this was built" section, written by the owner (D5).
Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import tarfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WAIT_DAYS = 14
REQUIRED = ("LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CITATION.cff")
SKIP_SCAN = {"audit/disclosure.toml", "uv.lock", "web/package-lock.json"}
SECRET = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{16,}|\bsk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{30,}|"
    r"github_pat_[A-Za-z0-9_]{30,}|\bAKIA[0-9A-Z]{16}\b|xox[abprs]-[A-Za-z0-9-]{10,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"@(example\.(org|com|net|invalid)|anthropic\.com)$|^noreply@", re.I)
LOCAL_PATH = re.compile(r"(?<![}\w])/(home/[a-z]+|root|Users/[A-Za-z]+)/")


@dataclass(frozen=True)
class Problem:
    """One thing that blocks publication."""

    kind: str
    where: str
    detail: str

    def __str__(self) -> str:
        return f"{self.kind:10} {self.where}: {self.detail}"


def load_projects(root: Path = ROOT) -> list[dict[str, object]]:
    with (root / "audit" / "disclosure.toml").open("rb") as f:
        return list(tomllib.load(f).get("project", []))


def blocked_names(projects: list[dict[str, object]], today: dt.date) -> dict[str, str]:
    """Map each name that may not appear yet to the reason."""
    out: dict[str, str] = {}
    for p in projects:
        if p.get("status") != "reported":
            continue
        sent = str(p.get("sent") or "")
        if not sent:
            reason = f"{p['name']}: finding not sent to the maintainers yet (H12)"
        else:
            allowed = dt.date.fromisoformat(sent) + dt.timedelta(days=WAIT_DAYS)
            if today >= allowed:
                continue
            reason = f"{p['name']}: may be named from {allowed.isoformat()}"
        for n in p.get("names", []):  # type: ignore[attr-defined]
            out[str(n).lower()] = reason
    return out


def scan_text(where: str, text: str, names: dict[str, str]) -> list[Problem]:
    """Problems in one file's text (or one path)."""
    problems: list[Problem] = []
    low = text.lower()
    for name, reason in names.items():
        if name in low:
            problems.append(Problem("name", where, reason))
    for m in SECRET.finditer(text):
        problems.append(Problem("secret", where, m.group(0)[:12] + "…"))
    for m in EMAIL.finditer(text):
        if not EMAIL_OK.search(m.group(0)):
            problems.append(Problem("email", where, m.group(0)))
    for m in LOCAL_PATH.finditer(text):
        problems.append(Problem("path", where, m.group(0)))
    return problems


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if line]


def scan_tree(root: Path, names: dict[str, str]) -> list[Problem]:
    problems: list[Problem] = []
    for rel in tracked_files(root):
        problems += [p for p in scan_text(rel, rel, names) if p.kind == "name"]
        if rel in SKIP_SCAN:
            continue
        path = root / rel
        if rel.endswith(".tar.gz"):
            with tarfile.open(path) as tar:
                for member in tar.getmembers():
                    f = tar.extractfile(member) if member.isfile() else None
                    if f is not None:
                        text = f.read().decode("utf-8", "replace")
                        found = scan_text(f"{rel}:{member.name}", text, {})
                        problems += [p for p in found if p.kind == "secret"]
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        problems += scan_text(rel, text, names)
    return problems


def scan_history(root: Path) -> list[Problem]:
    """Secrets anywhere in past commits (a public repository shows its history)."""
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=root, capture_output=True, text=True
    ).stdout.strip()
    if shallow == "true":
        return [Problem("history", "git", "shallow clone; fetch full history to check it")]
    log = subprocess.run(
        ["git", "log", "--all", "-p", "--no-color", "--format=commit %H"],
        cwd=root, capture_output=True, text=True, errors="replace", check=True,
    ).stdout  # fmt: skip
    problems: list[Problem] = []
    commit = "?"
    for line in log.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1][:10]
        elif line.startswith("+") and (m := SECRET.search(line)):
            problems.append(Problem("secret", f"history {commit}", m.group(0)[:12] + "…"))
    authors = subprocess.run(
        ["git", "log", "--all", "--format=%ae"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    for email in sorted(set(authors)):
        if not EMAIL_OK.search(email):
            problems.append(Problem("email", "commit author", email))
    return problems


def check_files(root: Path) -> list[Problem]:
    problems: list[Problem] = []
    for f in REQUIRED:
        path = root / f
        if not path.exists():
            problems.append(Problem("missing", f, "required before going public"))
        elif "(to fill)" in path.read_text(encoding="utf-8"):
            problems.append(Problem("owner", f, "has a part marked '(to fill)' for the owner"))
    meta = root / "pyproject.toml"  # the package's authors (H15)
    if meta.exists() and "(to fill)" in meta.read_text(encoding="utf-8"):
        problems.append(Problem("owner", "pyproject.toml", "authors: the owner's name (H15)"))
    readme = (root / "README.md").read_text(encoding="utf-8")
    if not re.search(r"^## How this was built", readme, re.M):
        why = "section '## How this was built' is written by the owner (plan D5)"
        problems.append(Problem("owner", "README.md", why))
    return problems


def run(root: Path = ROOT, today: dt.date | None = None, history: bool = True) -> list[Problem]:
    names = blocked_names(load_projects(root), today or dt.date.today())
    problems = check_files(root) + scan_tree(root, names)
    if history:
        problems += scan_history(root)
    return list(dict.fromkeys(problems))  # one line per file and reason


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", action="store_true", help="print the problems, exit 0")
    ap.add_argument("--today", type=dt.date.fromisoformat, help="date to check against")
    ap.add_argument("--no-history", action="store_true", help="skip the git history scan")
    args = ap.parse_args()
    problems = run(today=args.today, history=not args.no_history)
    by_kind: dict[str, int] = {}
    for p in problems:
        by_kind[p.kind] = by_kind.get(p.kind, 0) + 1
    for p in problems:
        print(p)
    summary = ", ".join(f"{k} {n}" for k, n in sorted(by_kind.items())) or "nothing"
    print(f"publish-check: {'READY' if not problems else 'NOT READY'} ({summary})")
    return 0 if args.report or not problems else 1


if __name__ == "__main__":
    sys.exit(main())
