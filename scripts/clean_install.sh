#!/usr/bin/env bash
# Build the wheel, install it into a fresh virtual environment outside the repository,
# and run `oncecall check` against the simulated payments service from that install.
# MCP_VERSION=2.1.0 installs that `mcp` (the lowest allowed); unset, the newest allowed.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
uv build --quiet --wheel --out-dir "$T/dist" "$REPO"
uv venv --quiet --python 3.12 "$T/venv"
if [ -n "${MCP_VERSION:-}" ]; then
  uv pip install --quiet --python "$T/venv/bin/python" "$T"/dist/oncecall_mcp-*.whl "mcp==$MCP_VERSION"
else
  uv pip install --quiet --python "$T/venv/bin/python" --resolution highest "$T"/dist/oncecall_mcp-*.whl
fi
echo "== mcp $("$T/venv/bin/python" -c 'import importlib.metadata as m; print(m.version("mcp"))')"
cp "$REPO/docs/examples/check-payments.toml" "$T/check.toml"
cd "$T"   # nothing from the repository on the path
OC="$T/venv/bin/oncecall"
"$OC" check --stdio "$OC world --service payments --mode keys" --config check.toml > keys.txt || true
"$OC" check --stdio "$OC world --service payments --mode lookup_only" --config check.toml > nokeys.txt || true
echo "== keys";    grep '^pay_invoice' keys.txt
echo "== lookup_only (no keys)"; grep '^pay_invoice' nokeys.txt
grep -q '^pay_invoice' keys.txt || { echo "FAIL: no result from the installed package"; exit 1; }
grep -q 'repeats' nokeys.txt || { echo "FAIL: a service without keys should repeat"; exit 1; }
grep '^pay_invoice' keys.txt | grep -q ' safe' || { echo "FAIL: a retry with the same key should be safe"; exit 1; }
"$OC" check --stdio "$OC world --service orders --mode keys" --preset orders --report preset.md > /dev/null
grep -q '| redeem | retry, same key | safe |' preset.md || { echo "FAIL: the packaged preset or report"; exit 1; }
echo "== preset orders, report: ok"
"$T/venv/bin/python" -c "import oncecall, sys; assert 'site-packages' in oncecall.__file__, oncecall.__file__"
"$OC" --help > /dev/null
"$T/venv/bin/python" -c "from oncecall.testing import assert_retry_safe"
"$T/venv/bin/python" - <<'PY'
from oncecall import resources
assert resources.checkout() is None, "the wheel must not find a checkout"
targets = sorted(p.name for p in resources.audit_targets().glob("*.toml"))
assert len(targets) == 13, targets
assert resources.published_results().is_file()
PY
set +e; "$OC" audit --report > audit.txt; code=$?; set -e
[ "$code" = 2 ] && grep -q "needs a checkout" audit.txt || { echo "FAIL: audit from a wheel"; exit 1; }
echo "== package data and the checkout-only commands: ok"
"$OC" demo > demo.txt || { cat demo.txt; echo "FAIL: oncecall demo from the wheel"; exit 1; }
grep -q 'repeats (2 payments)      safe (1 payment)' demo.txt || { echo "FAIL: demo story"; exit 1; }
# `uvx` from the wheel with an empty cache: what a first-time user waits for.
start=$(date +%s)
UV_CACHE_DIR="$T/uvx-cache" uvx --quiet --from "$(ls "$T"/dist/oncecall_mcp-*.whl)" oncecall demo > uvx.txt
took=$(( $(date +%s) - start ))
grep -q 'check --strict    fail' uvx.txt || { echo "FAIL: uvx oncecall demo"; exit 1; }
echo "== uvx oncecall demo from the wheel, empty cache: ${took} s"
[ "$took" -lt 30 ] || { echo "FAIL: demo took ${took} s (limit 30)"; exit 1; }
echo "clean install: ok"
