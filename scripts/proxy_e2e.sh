#!/usr/bin/env bash
# End-to-end: a lookup-only payments service repeats payments when called directly,
# and does not when the oncecall proxy (read_back mode) sits in front of it.
# PROXY_MODE=observe runs the proxy in observe mode instead: it must log what it would
# have stopped and change nothing, so the repeats stay (user journey 2 in docs/PLAN.md).
set -euo pipefail
O="${ONCECALL:-uv run oncecall}"
T="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$T"' EXIT
cat > "$T/proxy.toml" <<CFG
mode = "${PROXY_MODE:-enforce}"
store = "$T/proxy.db"
log = "$T/decisions.jsonl"
[tool.pay_invoice]
offers = "read_back"
business_key = ["invoice_id"]
in_flight_bound = 2
[tool.pay_invoice.read_back]
tool = "lookup"
arguments = { tool = "pay_invoice", reference = "{invoice_id}" }
CFG
$O world --service payments --mode lookup_only --transport http --port 8702 > "$T/world.log" 2>&1 &
sleep 4
$O proxy --config "$T/proxy.toml" --upstream-url http://127.0.0.1:8702/mcp \
  --transport http --port 8703 > "$T/proxy.log" 2>&1 &
sleep 4
args=(--config docs/examples/check-payments.toml --fault duplicate_delivery --fault late_commit)
$O check --url http://127.0.0.1:8702/mcp "${args[@]}" > "$T/direct.txt" 2>&1 || true
$O check --url http://127.0.0.1:8703/mcp "${args[@]}" > "$T/proxied.txt" 2>&1 || true
echo "== direct"; grep '^pay_invoice' "$T/direct.txt"
echo "== through the proxy"; grep '^pay_invoice' "$T/proxied.txt"
grep -q 'repeats' "$T/direct.txt" || { echo "FAIL: direct should repeat"; exit 1; }
if [ "${PROXY_MODE:-enforce}" = observe ]; then
  grep -q 'repeats' "$T/proxied.txt" || { echo "FAIL: observe mode must not change results"; exit 1; }
  test -s "$T/decisions.jsonl" || { echo "FAIL: observe mode logged no decisions"; exit 1; }
  echo "proxy e2e (observe): ok, $(wc -l < "$T/decisions.jsonl") decisions logged"; exit 0
fi
if grep '^pay_invoice' "$T/proxied.txt" | grep -qv ' safe'; then
  echo "FAIL: proxied should be safe everywhere"; exit 1
fi
for store in "$T/operator.db" ${ONCECALL_TEST_POSTGRES_URL:+"$ONCECALL_TEST_POSTGRES_URL"}; do
  echo "== a person decides ($(case "$store" in postgres*) echo Postgres ;; *) echo SQLite ;; esac))"
  ${PYTHON:-uv run python} scripts/proxy_operator_e2e.py "$store"
done
echo "proxy e2e: ok"
