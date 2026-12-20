#!/usr/bin/env bash
# T173: build the wheel, install it outside the checkout, and reproduce audited targets
# from the installed package (network: the pinned servers are downloaded once).
#   bash scripts/reproduce_wheel.sh filesystem sqlite
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
uv build --quiet --wheel --out-dir "$T/dist" "$REPO"
uv venv --quiet --python 3.12 "$T/venv"
uv pip install --quiet --python "$T/venv/bin/python" "$T"/dist/oncecall_mcp-*.whl
cd "$T"   # nothing from the repository on the path
"$T/venv/bin/oncecall" reproduce --list
for target in "$@"; do
  echo
  "$T/venv/bin/oncecall" reproduce "$target"
done
