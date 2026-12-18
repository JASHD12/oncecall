# Round `frameworks2`: does a version change alter what a lost response does? (T190)

Written and committed on 2026-12-17 before any run of this round. Changes after the
first run are listed at the end with the reason, and do not touch the rule.

## Question

Round `frameworks1` ran one package set per framework. Between its two MCP Python
clients, what the caller saw after a lost response differed (2.3.0 raised an error,
1.30.0 gave no answer within the driver's time limit), but the count of service calls
and effects did not. This round asks whether a framework's own version changes the
number of times the call reaches the service, or the number of payments, under the
same option and fault.

## Version sets (chosen by rule, read from PyPI on 2026-12-17)

For each framework of `audit/frameworks/frameworks.toml`, the package that names it
gets up to three versions:

- **round 1**: round 1's pins, unchanged. This set runs again in this round as the
  control: it shows what changes between two runs of the same packages under this
  round's conditions.
- **newest**: the newest stable release (not a pre-release, not yanked) uploaded on or
  before `exclude_newer` below. Where it equals round 1's pin, the round 1 set stands
  for it and it does not run twice.
- **older**: the newest stable release uploaded on or before 2026-06-17 (six months
  before the day) that still installs with the framework's driver. If the driver cannot
  run with it (it does not resolve, or the driver fails before the first call because
  an API it uses is missing), the next three older stable releases are tried in turn;
  if none runs, the framework has no older set and the reason is recorded.

Other packages listed for a framework (companions such as `langchain-core`) keep round
1's pins in the round 1 set. In the newest and older sets they are not pinned: `uv`
picks the newest release compatible with the framework's version as of
`exclude_newer`. Every run records the versions it resolved.

`exclude_newer` for this round: `2026-12-17T14:45:00Z`.

| framework | package | round 1 | newest | older (first candidate) |
|---|---|---|---|---|
| mcp-python-client | `mcp` (2.x driver) | 2.3.0 | 2.3.0 (= round 1) | none: no stable 2.x before 2026-07-28; 1.28.0 is a 1.x release, which this driver's API does not run with |
| openai-agents | `openai-agents` | 0.27.0 | 0.27.0 (= round 1) | 0.17.5 (2026-06-11) |
| langgraph | `langgraph` | 1.3.3 | 1.3.4 (2026-12-16) | 1.2.5 (2026-06-12) |
| langchain-mcp | `langchain` | 1.7.0 | 1.7.0 (= round 1) | 1.3.9 (2026-06-12) |
| mcp-python-client-1.30 | `mcp` (1.x driver) | 1.30.0 | 1.30.0 (newest 1.x; = round 1) | 1.28.0 (2026-06-16) |
| claude-agent-sdk | `claude-agent-sdk` | 0.2.195 | 0.2.198 (2026-12-16) | 0.2.104 (2026-06-17) |

## Options, faults, model

- Options and faults as in round 1 (`frameworks.toml`): `timeout_after_commit` (the
  answer held for 8 s), `lost_response`, `error_after_commit` (a 502 after the commit).
- One fault added for `langgraph` and `langchain-mcp`, under each of their options:
  `error_after_return`. The proxy forwards everything; the driver's tools node lets the
  tool call return and then raises `ConnectionError` once, as a later step of the same
  node would. This is the case of `mcp-retry-repro` (T189) that round 1 did not have:
  all round 1 faults were on the call itself. Raised once, not twice as in that
  repository, so a node retried once shows two payments.
- The model is scripted, as in round 1: it asks once for one payment, then ends the run
  whatever the tool returned. No model calls, no cost.
- The driver's time limit stays 1,200 s.

## Conditions

Cases run several at a time (`--jobs`), each with its own service, proxy, ports and
throwaway environment, on one machine (the agent's container). The round 1 set runs
under the same conditions, which is why it is the control.

## What counts as a difference, and what follows

A difference is a pair of rows of the same framework, option and fault, from two
version sets of this round, whose `calls` or `payments` differ. Each such pair is run
once more, both rows; it counts only if both rows give the same numbers again. A row
of the round 1 set that differs from round 1's stored row is reported as run-to-run
variation, not as a version difference.

Rule for `oncecall compare` (from T190): the command is built only if at least one
framework shows a counted difference. If no difference counts, it is not built, and
`docs/DECISIONS.md` records that.

## Published

`audit/results/frameworks2.json` (all rows, with the version set and the resolved
versions), and a section "Round 2: what changed between versions" in
`docs/FRAMEWORKS.md`, as found. Round 1's table stays as published.

## Changes after the first run

None. The rule, the sets and the code were those of the commits before the run.
After the run, `--report` gained one computed sentence on the added fault, and
`normalise` now also removes the machine's path to the drivers; it was applied to the
four stored probe tracebacks that held it (`langchain-mcp`). No number changed.

## After the run (2026-12-17)

Run with `uv run oncecall frameworks --round frameworks2 --jobs 6`, six cases at a
time, on the agent's container (4 CPUs). 136 cases.

- No pair of version sets differed in calls or payments under the same option and
  fault, so no pair needed the second run and none counted. The round 1 set gave the
  same calls and payments as round 1's stored rows in every case.
- Rule for `oncecall compare`: no counted difference, so it is not built.
- Fault `error_after_return`: with a node retry policy, the payment happened twice in
  every version of `langgraph` (1.2.5, 1.3.3, 1.3.4) and in `langchain-mcp` 1.7.0; with
  no retry policy, once, and the run ended with the error.
- Older sets that did not run, and why (diagnosed after the run with the same
  resolution, `uv run --isolated --exclude-newer 2026-12-17T14:45:00Z`):
  - `langchain-mcp`: `langchain` 1.3.9 to 1.3.6 have no module `langchain.mcp`
    (`ModuleNotFoundError`), which the driver imports.
  - `openai-agents`: with 0.17.5 to 0.17.2 (they resolve `openai` 2.54.0; 0.27.0
    resolves 3.72.0) the driver stopped before the first call with a
    `ValidationError` for `InputTokensDetails` (`cache_write_tokens` required). The
    rule pins only the framework's own package, so this set is not compared.
- Limits: one run per case (the rule asks for a second only where a pair differs);
  the round 1 set is the only control for run-to-run variation; the older set is six
  months back for four frameworks and none for two.
