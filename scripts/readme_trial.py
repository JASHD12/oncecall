#!/usr/bin/env python3
"""A scripted run of the README's first commands in a clean container (T174).

    python3 scripts/readme_trial.py            # needs Docker; prints the time to a table

Takes the first ```bash block of README.md, exactly as printed, and runs it in a fresh
`python:3.12-slim` container, timed from the container's start to the result table.
Two things differ from a reader's run, and the output says so: `uv` is installed with
pip first (the README says it needs uv), and until the public repository and the first
release exist, the package source in the install line is replaced by a wheel built from
this checkout. This is a scripted run, not one of the timed trials by people (H29).
Behind a proxy that re-signs TLS, set SSL_CERT_FILE and HTTPS_PROXY: the container
then uses the host network and that CA.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "python:3.12-slim"
SOURCE = re.compile(r"git\+https://github\.com/[^/\s]+/oncecall")
LIMIT_S = 300


def readme_commands(readme: Path = ROOT / "README.md") -> list[str]:
    """The commands of the README's first bash block, comments removed."""
    text = readme.read_text(encoding="utf-8")
    block = re.search(r"```bash\n(.*?)```", text, re.S)
    if not block:
        raise SystemExit("README.md has no bash block")
    joined = block.group(1).replace("\\\n", " ")
    lines = [re.sub(r"\s+#.*$", "", ln).strip() for ln in joined.splitlines()]
    lines = [re.sub(r"\s+", " ", ln) for ln in lines]
    return [ln for ln in lines if ln and not ln.startswith("#")]


def main() -> int:
    commands = readme_commands()
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["uv", "build", "-q", "--wheel", "--out-dir", tmp, str(ROOT)], check=True)
        wheel = next(Path(tmp).glob("oncecall_mcp-*.whl")).name
        script = [c if not SOURCE.search(c) else SOURCE.sub(f"/w/{wheel}", c) for c in commands]
        shell = "set -e\npip install -q --root-user-action=ignore uv\n" + "\n".join(script)
        docker = ["docker", "run", "--rm", "-v", f"{tmp}:/w:ro"]
        ca = os.environ.get("SSL_CERT_FILE")
        if ca and os.environ.get("HTTPS_PROXY"):
            docker += ["--network", "host", "-v", f"{ca}:/ca.crt:ro"]
            for name in ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy"):
                if name in os.environ:
                    docker += ["-e", f"{name}={os.environ[name]}"]
            docker += ["-e", "SSL_CERT_FILE=/ca.crt", "-e", "PIP_CERT=/ca.crt"]
        subprocess.run(["docker", "pull", "-q", IMAGE], check=True, capture_output=True)
        start = time.monotonic()
        done = subprocess.run(
            [*docker, IMAGE, "sh", "-c", shell], capture_output=True, text=True, timeout=600
        )
        seconds = time.monotonic() - start
    out = done.stdout + done.stderr
    print(out)
    table = re.search(r"^tool\s+retry, no key\s+retry, same key", out, re.M)
    result = re.search(r"^result: (\w+)", out, re.M)
    print("commands, as printed in README.md:")
    for c in commands:
        print(f"  {c}")
    replaced = any(map(SOURCE.search, commands))
    print(f"install source replaced by the wheel of this checkout: {replaced}")
    ok = done.returncode == 0 and bool(table) and bool(result) and seconds < LIMIT_S
    print(
        f"readme trial: {'OK' if ok else 'FAILED'}: exit {done.returncode}, "
        f"result {result.group(1) if result else 'none'}, {seconds:.0f} s from container start "
        f"to the table (limit {LIMIT_S} s; image {IMAGE}, pulled before timing)"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
