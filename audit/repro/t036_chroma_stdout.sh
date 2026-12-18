#!/bin/sh
# T036: does chroma-mcp 0.2.6 write non-JSON-RPC text to stdout over the stdio transport?
# The MCP stdio transport reserves stdout for MCP messages; logs belong on stderr.
# Run from the repository root: sh audit/repro/t036_chroma_stdout.sh
# It sends one initialize request, stops the server after 60 s, and prints each stdout line with a
# verdict. Data go to a temporary directory, removed at the end.
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
init='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"repro","version":"0"}}}'
{ printf '%s\n' "$init"; sleep 30; } | HOME="$d" ANONYMIZED_TELEMETRY=False DO_NOT_TRACK=1 \
  timeout 60 uvx --exclude-newer 2025-08-15 chroma-mcp==0.2.6 --client-type persistent \
  --data-dir "$d/chroma" 2>"$d/stderr" >"$d/stdout" || true
while IFS= read -r line; do
  case "$line" in
    '{'*) echo "JSON-RPC: $(printf '%s' "$line" | cut -c1-80)" ;;
    *)    echo "NOT JSON-RPC: $line" ;;
  esac
done <"$d/stdout"
