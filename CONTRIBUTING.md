# Contributing

Thanks for looking. Issues and pull requests are welcome; small ones are easiest to
review.

## Before you open a pull request

```bash
uv sync --locked
make check          # lint, types, unit tests and a short simulated run; no network
```

`make check` must pass. Tests come with the change. For a change to the protocol core
(`src/oncecall/core/`), also run `make matrix` and say what the simulator showed.

## Rules the project keeps

- **Numbers come from stored results.** Every number in the README and the site is
  generated from files in `audit/results/` or `bench/results/` and checked by a test.
  Do not edit a number by hand; change the code or the data and regenerate.
- **Other people's software runs only in throwaway environments**, against local back
  ends, never against a live service.
- **Findings about other projects go to their maintainers first**, with 14 days before
  they are named here (`audit/disclosure.toml`).
- **No real money, no real messages.** Payments and e-mails are simulated.
- **Dependencies are few and locked** (`uv.lock`). A new one needs a reason in
  `docs/DECISIONS.md`.
- **The pre-registered replication does not change** after its first real episode
  (`bench/PREREGISTRATION.md`). Extra analyses are labelled exploratory.

## Add your server in one file

Copy `audit/contrib/sample-practice-orders.toml`, name it after your MCP server, fill in
the pinned package, the stdio command (a temporary directory or throwaway database, no
live service, telemetry off) and one call per write tool with a probe, and check it:

```bash
uv run oncecall audit --contrib --target <file name>
```

Open a pull request with that one file (`audit/contrib/README.md` explains each field;
the issue form "Add a server to the audit" works too). The published row is computed by
this repository's audit workflow, never taken from a pull request, and appears in a
second, labelled table in `docs/AUDIT.md`; `audit/SELECTION.md` stays the rule for the
main table. A declared hint that a retry contradicts is a finding: it goes to the
server's maintainers first and is shown 14 days after the report was sent.

## Security

Report vulnerabilities privately; see `SECURITY.md`.
