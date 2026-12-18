"""The scripted stub model for the live-mode browser journey (no network, no cost).

    uv run python scripts/live_stub.py PORTFILE

Serves Chat Completions on 127.0.0.1 with the naive policy (retry once after an error)
for each playground scenario, writes its port to PORTFILE, and runs until stopped.
Point the API at it with ONCECALL_LIVE_BASE_URL=http://127.0.0.1:<port>/v1 and a dummy
ONCECALL_HF_TOKEN (scripts/web_e2e.sh with E2E_LIVE=1).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from oncecall.api.live import instruction
from oncecall.api.playground import SCENARIO_CHOICES
from oncecall.bench.stub import Stub
from oncecall.check.run import SCENARIOS


def main() -> int:
    stub = Stub()
    for name in SCENARIO_CHOICES:
        (call,) = SCENARIOS[name]
        stub.register(instruction(call), "naive", [[call.tool, call.arguments]])
    port = stub.start()
    Path(sys.argv[1]).write_text(str(port), encoding="utf-8")
    while True:
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
