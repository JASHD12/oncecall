# Contributed audit targets

Add your MCP server to the audit in one file: copy
[`sample-practice-orders.toml`](sample-practice-orders.toml), name it after your server,
and open a pull request (or use the issue form "Add a server to the audit").

- `[server]`: the package and an exact version, the command that starts it on stdio
  (`{backend}` is a fresh temporary directory, `{home}` a throwaway home), and
  `selection`: why it is worth testing. Telemetry off, no live service, no credentials.
- One `[[tool]]` per write tool: the arguments of one call, with `{tag}` in a
  reference field, and a `[tool.probe]` that reads the effect (a read tool, a file the
  server writes, or a command). The format is the one of `audit/targets/` and
  `oncecall check` (README, "Checking an MCP server").
- Try it locally: `uv run oncecall audit --contrib --target <file name>`.

What happens then: results are computed only by this repository's audit workflow
(`.github/workflows/audit.yml`), never taken from a pull request, and shown in a second,
labelled table in `docs/AUDIT.md`. `audit/SELECTION.md` stays the rule for the main
table. If a tool declares `idempotentHint` or `readOnlyHint` and a retry repeats it,
that is a finding: it goes to the server's maintainers first, and the target's rows
appear only 14 days after the report was sent (`audit/disclosure.toml`).
