# `oncecall init` on the audit targets

`oncecall init --url <server>` (or `--stdio <command>`) writes a draft `oncecall.toml`
from the server's tool list. It calls `initialize` and `tools/list` and never a tool.
This page measures how much of the hand-written audit config (`audit/targets/*.toml`)
the draft already holds. The method below was written before the first computation;
no target value was set in advance.

## Method

- **Tool lists.** `scripts/init_eval.py --record` starts each audit target as the audit
  does (pinned command, throwaway back end) and stores what `tools/list` returned in
  `audit/results/init-tools.json`. The table is computed from that file and the target
  configs only (`uv run python scripts/init_eval.py`; a test recomputes it).
- **tools listed**: tools the server lists. **drafted**: `[[tool]]` entries the draft
  holds, not commented out (tools not marked read-only).
- **cases in the target**: `[[tool]]` entries a person wrote for the audit.
  **covered**: of those, cases whose tool the draft also holds.
- **fields edited**: over the covered cases, argument fields whose value in the target
  differs from the draft, or that only one of them has, plus a `key_argument` that
  differs. It counts what a person changed; a different placeholder (`oncecall-{tag}`
  against `w-{tag}`) counts, so this is an upper bound on what was needed.
- **tool probes**: covered cases whose hand-written probe calls a read tool, and of
  those, how many drafts proposed the same read tool. **file or command probes**:
  covered cases whose probe reads a file or runs a command; `init` cannot propose
  those (it sees only the tool list), so they always need a person.
- **TODO left**: places in the draft that `check` refuses until a person fills them.

## Result

<!-- init-table:start -->
Tool lists recorded on 2026-12-17 (`audit/results/init-tools.json`).

| target | tools listed | drafted | cases in the target | covered | fields edited | tool probes: proposed right / in the target | file or command probes | TODO left |
|---|---|---|---|---|---|---|---|---|
| basic-memory | 16 | 5 | 4 | 4 | 12 | 0 / 2 | 2 | 5 |
| chroma | 13 | 13 | 3 | 3 | 7 | 0 / 3 | 0 | 14 |
| dbhub | 2 | 1 | 2 | 2 | 2 | 0 / 0 | 2 | 1 |
| desktop-commander | 25 | 12 | 5 | 5 | 11 | 0 / 0 | 5 | 7 |
| filesystem | 16 | 6 | 6 | 6 | 11 | 0 / 0 | 6 | 0 |
| git | 14 | 6 | 4 | 4 | 7 | 0 / 0 | 4 | 6 |
| memory | 9 | 6 | 3 | 3 | 6 | 0 / 3 | 0 | 15 |
| mongodb | 27 | 9 | 4 | 4 | 16 | 2 / 4 | 0 | 9 |
| motherduck | 4 | 1 | 2 | 2 | 2 | 0 / 2 | 0 | 1 |
| qdrant | not recorded: MCPError: Connection closed (server: ValueError: Could not load model sentence-transformers/all-MiniLM-L6-v2 from any source.) | | 1 | | | | | |
| redis | 53 | 45 | 8 | 8 | 15 | 0 / 8 | 0 | 52 |
| serena | 22 | 12 | 6 | 6 | 15 | 0 / 0 | 6 | 5 |
| sqlite | 6 | 3 | 2 | 2 | 2 | 0 / 0 | 2 | 1 |
| **all 12 recorded** | 207 | 119 | 49 | 49 | 106 | 2 / 22 | 27 | 116 |
<!-- init-table:end -->

## What this shows and what it does not

Written after the first computation, from reading the drafts; the heuristics were not
changed after it, so the table is the first result.

- Most probes in the audit read a file or run a command (27 of the 49 cases). `init`
  sees only the tool list, so a person writes those; on servers whose state is reached
  through their own read tools it can do more.
- Of 22 hand-written tool probes, 2 drafts named the same read tool. The misses seen:
  tool names with a server prefix (`chroma_add_documents`: the verb is read as
  "chroma"), and reads with another noun than the write (`create_entities` and
  `read_graph`). A prefix rule and a fallback to the server's only read tool are
  candidates for a later version; they would be measured on servers outside this
  table first.
- Many TODOs come from servers that mark no tool read-only (every tool is drafted,
  reads included, when its name does not read like a read).
- qdrant was not recorded here: the server downloads an embedding model at start from
  a host this machine could not reach.

- It compares drafts with configs written for an audit, which test chosen cases with
  chosen probes; a server author testing their own server may need fewer edits.
- It does not run the drafts. On the simulated services the draft runs with no edit
  (`tests/test_practice.py`, `tests/test_init.py`).
