# Progress archive

Older done-log lines from `docs/PROGRESS.md`, newest first.

- 2026-12-16 T070: web API with results, stored playground traces, rate limits and a
  daily cap for an optional live model (off by default).
- 2026-12-16 T060: IdempotencyBench runs as published; `oncecall bench` with three
  adapters, pre-registration, cost estimate and a gated workflow (dry run only so far).
- 2026-12-16 T037: audit round 3 adds Serena, Qdrant (local) and Redis: Serena's
  `insert_after_symbol`, Qdrant's `qdrant-store` and Redis `rpush`, `lpop`, `xadd` repeat;
  no false hint (Redis declares no hints; Serena declares destructive, not idempotent).
  The CI audit (Redis and MongoDB services) matched all 50 cases.
- 2026-12-16 T038, T032b: mcp 1.30 client, Claude Agent SDK and `langchain.mcp` rows in
  docs/FRAMEWORKS.md; LangGraph session-timeout work-around tested; no new issue needed.
- 2026-12-16 T054: audit round 4 on five protection libraries (docs/LIBRARIES.md); two
  maintainer drafts with reproductions in the private repository (H12).
- 2026-12-16 T053: library harness (each call its own process; five hard cases):
  the reference is safe except expiry without keys; each of the five seeded bugs shows
  (docs/LIBRARIES.md).
- 2026-12-16 T052: `oncecall overhead` (also in CI, as an artifact): on this container
  the proxy adds about 5 to 6 ms median for a new operation over a direct local call;
  a replay is answered from the store and is faster than a direct call.
- 2026-12-16 T051: `@once` decorator (sync and async) on the reference core: one
  effect under lost response, 502 after commit and late commit with keys or read-back;
  held without either; the read-back limit kept as a test.
- 2026-12-16 T050: `oncecall proxy` (observe, enforce, approval, release); `make
  proxy-e2e` in CI: a lookup-only service repeats under duplicate delivery and late
  commit when called directly, and is safe through the proxy.
- 2026-12-16 T042, T043, T011b: Postgres tests run in CI; record retention and a retry
  after expiry (only a service with keys stays at one effect).
- 2026-12-16 T040, T041: reference core (protocol as a generator of actions; memory,
  SQLite, Postgres stores; hash-chained log) and deterministic simulator: the
  reference keeps all seven invariants over 3,000 schedules, all five seeded bugs are
  caught, the read-back limit is kept as a test; one limit found (BUGS_FOUND.md).
- 2026-12-16 T005: `docs/DESIGN.md` (states, transitions, guarantee table, rejected
  alternatives); mycelium's failure model read and credited.
- 2026-12-16 T036: chroma-mcp stdout reproduced; already reported upstream (#66).
- 2026-12-16 T022: delivery faults `duplicate_delivery` and `late_commit` in the fault
  proxy (arm/release control) and in `oncecall check --fault`; 298 tests.
- 2026-12-16 T033: not reproduced: `auto` mode connects to all three reference servers
  (`audit/repro/t033_auto_mode.py`); no issue draft. T034, T035 closed.
- 2026-12-15 T001: skeleton, Makefile, CI workflow, licence, state files.
- 2026-12-15 T010: simulated payments world, fault injector, two scripted clients,
  `oncecall matrix`; 107 tests pass.
- 2026-12-15 T002: repository created (private); first CI run green.
- 2026-12-15 T003: `docs/RELATED_WORK.md` from sources read today; both gaps hold as far
  as these sources go; LIMBO numbers in the plan corrected.
- 2026-12-15 T004: official MCP Python SDK for world and checker; proxy library in M5.
- 2026-12-16 T032a: which layer retries (`docs/FRAMEWORKS.md`): 24 cases over the MCP
  Python client, OpenAI Agents SDK and LangGraph; the payment repeated only with a
  retry option on, and the model then saw a success; LangGraph hangs after a dropped
  stream. The 20 cases that finish gave the same result in a second run.
- 2026-12-16 T031: audit round 2, ten servers chosen by downloads (`audit/SELECTION.md`);
  no false hint; nine run locally twice with identical results, MongoDB in CI; 285 tests.
- 2026-12-15 T030: audit harness and round 1 (filesystem, memory, git reference servers):
  every declared hint held under a lost response; 273 tests.
- 2026-12-15 T021: `assert_retry_safe` helper for server authors; CI example.
- 2026-12-15 T020: `oncecall check` (keyless and same-key retry rounds, lookup or file
  probes, hint check); flags the unsafe world modes, passes the safe one; 264 tests.
- 2026-12-15 T012: world services as MCP servers (official SDK) over memory, stdio and
  Streamable HTTP; ground truth server-side or in a JSON-lines file; 258 tests pass.
- 2026-12-15 T011a: orders and notify scenarios, intended repeats; 251 tests pass.
