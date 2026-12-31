# Tasks

Derived from milestone table B11 of `docs/PLAN.md`. `[x]` done, `[ ]` open, `[!]` blocked.
A task is ticked only when its "Done when" checks were run and passed.

## M0. Groundwork

- [x] T001: Project skeleton, `Makefile`, CI workflow, licence, state files.
  Done when: `make check` passes locally.
- [x] T002: CI green on `main`.
  Done when: the first push shows a green `ci` run.
- [x] T003: Re-read every work in B2 and write `docs/RELATED_WORK.md`, one paragraph
  each on what it covers. Confirm the two gaps of B1 (no cross-package test, no
  checker for one's own MCP server) or change the plan.
  Done when: each prior work has a paragraph with its link and read date.
- [x] T004: Read the MCP revision 2026-07-28 (re-send after a broken stream,
  cancellation, annotations, input requests, Tasks extension), the MCP Python SDK v2
  and FastMCP 4. Decide which to build on.
  Done when: the choice and its reason are in `docs/DECISIONS.md`, facts in
  `docs/SOURCES.md`.
- [x] T005: `docs/DESIGN.md`: the protocol of B5 with the guarantee table and rejected
  alternatives; read mycelium-runtime's repository first and credit it.
  Done when: every state transition and every row of the guarantee table is written down.

## M1. World, faults, scripted clients

- [x] T010: Payments service in four modes, append-only ground truth, fault injector
  with eight faults, blind and careful scripted clients, `oncecall matrix`.
  Done when: a blind retrier duplicates in every `lost_response` run, a careful one in
  none; same seed, same result (`tests/test_world_m1.py`).
- [x] T011a: Scenarios for `orders` (two instalments of one plan, same amount, both
  intended) and `notify`; `suppressed` counts intended effects reported done that
  never happened.
  Done when: the same M1 checks hold for all three services; wrongly suppressed
  intended repeats are counted (`tests/test_world_scenarios.py`).
- [x] T011b: Faults `crash_resume`, `concurrent_duplicate`, `store_down`,
  `key_expired`. Depends on the core (M4), since they concern the caller's own store.
  Crash, concurrent callers and store outages are in the simulator (T041); key
  expiry is T043.
  Done when: each has a test against the reference core and a broken variant.
- [x] T012: Serve the world's services as MCP servers (stdio and Streamable HTTP),
  ground truth outside the caller's reach. Depends on T004.
  Done when: an MCP client test pays an invoice through each transport.

## M2. `oncecall check` (see B11 for the remaining milestones)

- [x] T020: `oncecall check <server>`: for each write tool, lose the response, send
  again, count effects through a configured probe; check `readOnlyHint` and
  `idempotentHint`. Depends on T012.
  Done when: it flags the unsafe modes of the world and passes the safe ones.
- [x] T021: test helper `oncecall.testing.assert_retry_safe` and a documented CI example.
  Done when: one command works from a clean install.

- [x] T022: Faults beyond a lost response in the checker: a late commit and a request
  delivered twice need something between client and server: the fault proxy of T032a
  with an arm/release control (`--fault`, Streamable HTTP only).
  Done when: `oncecall check` reports `late_commit` and `duplicate_delivery` rounds.

## M3. Audit round 1

- [x] T030: Audit harness (`oncecall audit`, `audit/targets/*.toml`, pinned versions,
  throwaway back ends, allowlisted environment for target servers), the checker's
  state probes, and round 1 on the three official reference servers with write tools
  (filesystem, memory, git); `docs/AUDIT.md` generated from `audit/results/round1.json`.
  Done when: a rerun gives identical stored results; one command per case reproduces it.
- [x] T031: Pick about seven more servers by a public popularity measure, recorded with
  its date, that run against a local back end without any account; add them as targets.
  Done when: each has a target file and a result in the next round.
- [x] T032a: Frameworks and protocol clients, driven by a scripted model: which layer
  retries after a timeout, a dropped stream or a 502 after the effect, by default and
  with each retry option (MCP Python client, OpenAI Agents SDK, LangGraph with the
  LangChain MCP adapters). `docs/FRAMEWORKS.md` from `audit/results/frameworks1.json`.
  Done when: a table with one reproduction per row.
- [x] T032b: The same for the Claude Agent SDK. It runs the Claude Code CLI, which needs
  a model endpoint, so the scripted model needs a local stand-in for the Messages API;
  first read the SDK's and CLI's documentation on custom endpoints and telemetry.
  Done when: its rows in the table, same method.
  Result: a local Messages-API stub, telemetry and updates off, no account. One call in
  every case; after a dropped stream the model is told the outcome is unknown.
- [x] T038: From T032a, for the owner to report (drafts in the private repository):
  (1) LangGraph with langchain-mcp-adapters 0.3.2 (resolved `mcp` 1.30.0) never
  returns after a dropped response stream: it opens a GET stream, apparently to
  resume, and waits, whatever its timeouts. First find out whether the `mcp` 1.30.0
  client alone does the same. (2) Retry options that re-send a call after an
  ambiguous failure (OpenAI Agents SDK `max_retry_attempts`, LangGraph `RetryPolicy`)
  repeat a payment and hand the model a success: check whether their documentation
  warns about side effects, and draft a tested retry-safe example where it does not.
  Done when: a reproduction and a draft per item.
  Result: (1) the `mcp` 1.30.0 client alone hangs the same way; a session read
  timeout ends it, also inside LangGraph (`session_kwargs`). Known upstream (#1577,
  closed: fixed in 2.x, 1.x gets only critical fixes) and the adapter is archived; its
  successor `langchain.mcp` (tested as `langchain-mcp`) neither hangs nor repeats. A note,
  no new issue. (2) Both retry options are documented as unsafe for side effects
  (SOURCES.md): no draft needed.
- [x] T033: Reproduce cleanly whether the official Python SDK client in `auto` mode
  fails to connect over stdio to the reference servers, while `legacy` works (seen
  2026-12-15). If confirmed, draft an issue for the owner (drafts live in the private
  repository).
  Done when: a minimal reproduction script and a yes or no.
  Result 2026-12-16: no. `audit/repro/t033_auto_mode.py` and the audit harness itself
  connect in both modes to all three servers (`mcp` 2.3.0). The first version of the
  script failed on git in both modes because it passed too little of the environment
  (uvx could not reach PyPI through the proxy); the failure of 2026-12-15 may have had
  a cause of that kind, but that is not shown. No issue draft.
- [x] T034: For each finding, a draft for the maintainers (private repository); the
  owner files it. None: rounds 1 and 2 found no contradicted hint. Observations
  outside retry scope are T036 and T038.
- [x] T035: Run `audit.yml` once in CI and compare its result with round 1.
  Result: runs on 1d3ddf7 and 3f16e51 matched the local results for every target
  that ran in both (T031); the MongoDB result of round 2 comes from CI.
- [x] T036: Observations outside retry scope, each with a reproduction and a draft for
  the maintainers in the private repository: chroma-mcp 0.2.6 writes plain text
  ("Starting MCP server") to stdout, which the stdio transport reserves for MCP
  messages. Done when: a one-command reproduction and a draft.
  Result: `audit/repro/t036_chroma_stdout.sh` shows two plain-text lines before the
  first JSON-RPC message. Already reported upstream (issue #66; PRs #67, #81), so the
  note in the private repository advises no new issue.
- [x] T037: Audit round 3: serena-agent (eligible in `audit/SELECTION.md`, deferred) and
  the next eligible servers by downloads. Done when: each has a target and a result.
  Result: serena-agent 2.1.0, mcp-server-qdrant 0.8.1 (local path) and redis-mcp-server
  0.5.1 (local Redis; a service container in CI). Round 3 = round 2 rows plus these:
  13 servers, 50 cases, 0 false hints, 15 repeat (docs/AUDIT.md).

## M4. Reference core and simulator

- [x] T040: Keys (business key or canonical arguments, request hash, downstream key)
  and the protocol as a pure state machine (`src/oncecall/core/`), with stores in
  memory, SQLite and Postgres, a hash-chained decision log and a runner.
  Done when: unit tests cover replay, conflict, re-send with the same key, read-back,
  hold, fail closed, lease wait and take-over; a crash after every step recovers to
  one effect; 30 threads claiming one SQLite key give one winner.
- [x] T041: Deterministic simulator (`src/oncecall/sim/`) with the seven invariants of
  DESIGN.md, Hypothesis property tests, the five seeded bugs, the known read-back
  limit as a test, `oncecall sim`, `nightly-sim.yml`, `docs/BUGS_FOUND.md`.
  Done when: the reference passes every seed in CI, each seeded bug is caught, the
  limit schedule shows its duplicate.
- [x] T042: Postgres in CI: 50 concurrent claims on one key give one winner; the
  protocol runs end to end on Postgres. Done when: CI runs both tests (not skipped).
- [x] T043: `key_expired` and record retention: records expire after a configured
  time, `unknown` never; the simulator injects a retry after expiry and shows which
  service modes stay safe. Done when: a test per mode and a line in DESIGN.md.
  Result: only the keys mode stays at one effect
  (`test_retry_after_the_record_expired`).
- [!] T044: The owner rewrites the core from DESIGN.md without reading the code, and
  the same tests pass against it (plan B11, D). BLOCKED(needs H8)

## M5. Proxy, decorator, protection libraries

- [x] T050: `oncecall proxy` (observe and enforce, per-tool TOML, approval for
  irreversible tools, `pending`, `approve`, `release`), on the reference core.
  Done when: unit tests cover executed, replayed, held, conflict, approval, release and
  observe; `make proxy-e2e` shows a lookup-only service repeating payments directly
  and safe through the proxy under duplicate delivery and late commit.
- [x] T051: `@once(...)` decorator for Python tool functions on the same core.
  Done when: the decorator passes the same simulated faults as the proxy in tests.
- [x] T052: Overhead: median and p99 latency of a call through the proxy against a
  direct call, measured in CI and written to `docs/OVERHEAD.md` by code.
- [x] T053: Library harness: one interface for protection libraries; proved on the
  reference core and its five seeded bugs (the bugs must show).
- [x] T054: Audit round 4: mycelium-runtime, library A, library E, deduplex,
  agentrelay, each in a throwaway environment, defaults and safest settings, on the five
  hard cases. Findings to maintainers first (drafts in the private repo).
  Result (docs/LIBRARIES.md): mycelium safe everywhere; library A repeats after a kill
  (lease reclaim re-runs the function); library E's stale take-over never fires with
  the README's settings, and re-runs the handler when it does; deduplex blocks a killed
  key for its TTL; agentrelay deduplicates only within a run, as documented. Drafts for
  library A and library E with standalone reproductions; the owner sends them (H12).

## M6. Replication on IdempotencyBench

- [x] T060: Read IdempotencyBench (repository, licence, MCP mode) and check that it runs
  as published, in a throwaway environment. Done when: its tests pass and its scripted
  grid rebuilds its committed summary. Result: commit 8d1c19c; code MIT, data CC BY
  4.0; 46 tests pass; `results/summary.csv` rebuilt identically.
- [x] T061: Runner (`oncecall bench`), plain-loop adapter, scripted stub model, the four
  conditions of B8, Wilson and McNemar, report; `bench/PREREGISTRATION.md`,
  `docs/COSTS.md`, `.github/workflows/bench.yml` with caps and an approval gate.
  Done when: the full planned grid runs as a dry run with the stub, and the report is
  rebuilt from the stored results by one command.
  Result: 768 episodes (3 adapters × 2 failures × 4 conditions × 32 tasks); one
  transient harness error (the proxied server closed during start-up) passed on
  `--retry-errors`; report in `docs/REPLICATION-DRYRUN.md`. The workflow retries harness
  errors once, inside the caps.
- [x] T062: LangGraph and OpenAI Agents SDK adapters on the same episode spec (read
  their current model-provider docs first). Done when: each passes the dry run.
  Result: both scored all 256 of their dry-run episodes, with the expected pattern
  (`none` duplicates in every episode, the other conditions in none).
- [x] T063: The paid run and its report (`docs/REPLICATION.md`). Done when: the table
  with intervals is rebuilt from the traces by one command, and the cost is within 20%
  of the estimate in `docs/COSTS.md`.
  Result: runs 49833227121 and 49834888700, 768 episodes, all scored; one repeated
  effect. `make replication-report` rebuilds the report from
  `bench/results/2026-12-16/`; `tests/test_replication.py` checks the notes against the
  rows and the traces. **The cost check missed:** 0.52 USD, 30% below the typical
  estimate (0.74 USD); output tokens were lower than assumed. Recorded, not hidden.
- [x] T064: Offer the adapters upstream: a draft for IdempotencyBench's maintainer in
  the private repository (the owner sends it). Done when: the draft exists with a
  one-command run of each adapter.
  Result: private `outreach/maintainers/idempotencybench-adapters.md`; `oncecall bench
  run --adapter NAME` gives the one-command run (each passed with `--limit 2`).

## M7. Web application

- [x] T070: FastAPI service: results, traces and a playground run by the scripted agent
  (menus only), with a daily cap for the optional live model. Done when: API tests
  pass, including one that hits the cap.
  Result: `src/oncecall/api/` (playground on the `once` decorator over the world's
  fault transport; SQLite store; per-client rate limits; live model off unless a
  deployment provides one); 31 tests incl. the cap.
- [x] T071: Next.js site: results, trace viewer, playground, method and limits; every
  page says research project, simulated services, no real payments. Done when: it
  builds and renders from stored results.
  Result: `web/` (static export); every number from `web/data/site.json`, built by
  `oncecall site-data` and tested against a fresh build; libraries anonymous until
  H11/H12; API CORS from `ONCECALL_API_ORIGINS`; CI job `web` builds it.
- [x] T072: Docker Compose for local runs and Playwright tests of the five user journeys
  in B3. Done when: the journeys pass locally and in CI.
  Result: `compose.yaml`; journeys 3–5 in `web/e2e/` (local `make web-e2e`, CI job
  `compose-e2e` against the compose stack, green on ea09c90); journeys 1–2 as
  `make proxy-e2e` and `make proxy-observe-e2e`.
- [x] T073: `docs/OPERATIONS.md` (health check, uptime and latency workflow, cost per
  live run, runbook, restore). Done when: each step was run once locally.
  Result: `oncecall ops probe|backup|restore`; `uptime.yml` (skipped until
  `ONCECALL_API_URL` is set after H7); probe, backup and restore run locally.
- [x] T074: Deploy (static site and API) and `deploy.yml`. Done when: the deployed
  journeys pass. Since 2026-12-16 done through M12 (a Hugging Face Space); closed by
  T116 on 2026-12-18 (run 50288655927).

## M8. Release

- [x] T080: Package build and a clean-install test in CI. Done when: a fresh
  environment installs the wheel and runs `oncecall check` on the world.
  Result: `make clean-install` (`scripts/clean_install.sh`): wheel into a fresh venv
  outside the repository; keyed world safe with the same key, lookup-only world
  repeats. CI job `package` runs it and keeps the wheel and sdist as an artifact.
- [x] T081: README for a new reader: what it is in one sentence and one number, each
  number from stored results. Done when: a test checks every number in it against
  its source file.
  Result: result lines generated by `oncecall site-data`; `tests/test_readme.py`
  checks them and every count in the prose against its code or result file, and
  fails on any number without a source.
- [x] T082: Study pack `docs/study/` (plan Part D3). Done when: each milestone has a page
  and questions.
  Result: six rebuild exercises with their test commands, a system-design walkthrough,
  durable execution (Temporal, Restate, DBOS; docs read 2026-12-16), the reference
  against two libraries, pages M0–M8; `tests/test_study.py` checks coverage and paths.
- [x] T083: Write-up draft, launch pack and demo-video script in the private
  repository (C2, D4). Done when: drafts exist, every number cited to a file.
  Result: private `launch/` (write-up with a source comment per number, launch pack
  gated on H11/H12, metrics sheet, two-minute demo script); the owner posts.
- [x] T084: Explain-back questions per milestone in the private repository's `prep/`
  (D2). Done when: each milestone has ten questions with honest answers.
  Result: `prep/oncecall-explain-back.md` (M0–M8, ten each) and two further private
  files (only confirmed facts).
- [x] T085: Publish to the package index. Done 2026-12-20 by T171 (0.1.0).
- [x] T086: Make the repository public.
  Result (2026-12-18): done by T102 as a public copy (`JASHD12/oncecall`, M11) rather
  than by opening this repository. What H11 still governs: the two libraries stay
  unnamed (`ONCECALL_NAME_LIBRARIES` unset) until H12 + 14 days.
- [!] T087: Launch. BLOCKED(needs H9)

## M9. Operation

- [!] T090: Monthly uptime and cost report from the scheduled workflow. Done when: the
  first month is reported. The probes run since 2026-12-18 (`uptime.yml`, every six
  hours, now that `ONCECALL_API_URL` is set). BLOCKED(needs a month of probes, from
  2027-01-18)

## M10. Extras the owner asked for (2026-12-16)

- [x] T091: Publication readiness. Done when: `make publish-check` lists everything that
  blocks going public (names before their 14-day date, secrets in files, traces and
  history, e-mail addresses, local paths, required files, the owner's D5 section),
  tests cover each kind, and CI reports it on every push.
  Result: `scripts/publish_check.py`, `audit/disclosure.toml`, SECURITY.md,
  CONTRIBUTING.md, CITATION.cff; CI job `publication` (report only). Today: no
  secrets, e-mail addresses or local paths; blocked by 20 mentions of the two
  unreported libraries and two owner parts (CITATION author, README D5).
- [x] T092: Exploratory rescoring of the payments memo. Done when: the stored traces
  are rescored with "memo contains the invoice id", labelled exploratory everywhere,
  with no change to the pre-registered results, and a test recomputes it.
  Result: `oncecall bench explore` (`bench/explore.py`, the benchmark's normalisation
  copied under its MIT licence). The benchmark's own rule, recomputed from the traces,
  matches the stored success in all 96 payments episodes (8 achieved); with "memo
  contains the goal memo" all 96 are achieved. Section at the end of
  `docs/REPLICATION.md`, marked not pre-registered.
- [x] T093: Standalone IdempotencyBench adapters. Done when: three scripts with no
  oncecall import, each with pinned requirements and a README, pass a dry run against
  the pinned benchmark commit in CI.
  Result: `bench/upstream/adapters/` (plain, LangGraph, OpenAI Agents SDK; a shared
  `_common.py` that uses the benchmark's own task list and prompts).
  `make upstream-adapters-dry` (CI) runs each in a fresh environment with only the
  benchmark and its requirements: IVR 1.0 with no mitigation and a resending stub, 0.0
  with `idem_keys` and a keyed stub. `tests/test_upstream_adapters.py` keeps each
  port's episode loop identical to the one used in the real run.
- [x] T094: Second-model replication, prepared. Done when: a cost estimate in
  `docs/COSTS.md`, a pre-registration addendum written before any episode, and the
  workflow option exist; the real run waits for the owner's approval (H13).
  Result: Claude Sonnet 5.5 on the plain adapter, 256 episodes, same tasks and
  settings (`bench/bench-sonnet.toml`); estimate 3.5 to 5.5 USD, cap 10 USD; addendum
  "second round" in `bench/PREREGISTRATION.md`; `bench.yml` input `config`;
  `oncecall bench compare` for the pre-registered cross-model test. A 4-episode dry
  run with the stub went through.
- [!] T095: Second round, run and report. Done when: the pilot's cost is checked
  against the stop rule, all 256 episodes are run or the stop is reported, and
  `docs/REPLICATION.md` has the round's tables and the cross-model comparison.
  BLOCKED(needs H13)

## M11. Public clean copy (docs/HANDOVER.md; first, everything public depends on it)

- [x] T100: Export. `audit/export.toml` and `scripts/public_export.py` build the public
  tree outside the repository: excluded files dropped, library data anonymous, blocked
  spellings replaced by their letters, lines with a blocked link dropped,
  `export-report.md` written, and `publish_check` run on the result. Done when: a test
  with a planted name in a file, a path, a link and an archive member exports clean,
  and CI job `public-export` runs lint and tests inside the exported tree.
  Result: `scripts/public_export.py`, rules in `audit/export.toml`, `make
  public-export`; CI job `public-export` exports and runs lint, types and all tests
  inside the copy (454 passed locally). `tests/test_public_export.py` plants a name in
  text, a link, a table, a path, an archive member and a detail; export of today's
  tree prints READY with the two owner parts open.
- [x] T101: Reading pass over every changed place for details that identify a project
  without its name. Done when: the report has a section "identifying details" and the
  owner has read it (H16).
  Result: agent's pass done (docs/PUBLIC_COPY.md, "Reading pass"); H16 done 2026-12-18
  by the owner's delegation (report READY, owner parts open: 0).
- [x] T102: First push to the public repository, one commit. Done when: public CI is
  green, its `publication` job prints `READY`, and an install from the public git
  address runs `oncecall check` in a fresh container.
  Result (2026-12-18): public `JASHD12/oncecall` commit d8e5da1 (first copy, 336 files);
  its CI failed only in job `public-export` (no `audit/export.toml` in the copy), fixed
  in the private CI (the job runs only where the repository is private) and synced as
  e03e743: CI 11 jobs success, 1 skipped, `publication` prints
  `publish-check: READY (nothing)`. In a fresh `python:3.12` container,
  `uvx --from git+https://github.com/JASHD12/oncecall` ran `oncecall init` and
  `oncecall check` on the payments world: `result: pass`, exit 0.
- [x] T103: The public-copy routine in `AGENTS.md` (export, guard, push after each
  task; no hand edits in the public clone; the owner's OK again when `export.toml` or
  `disclosure.toml` changes). Done when: it is written and one sync followed it.
  Result: routine in `AGENTS.md` and `docs/PUBLIC_COPY.md`; followed for T102 (d8e5da1)
  and the CI fix (e03e743): export READY, clone, replace all but `.git`, commit, push.

## M12. Hosted demo on a Hugging Face Space (replaces the server plan in T074)

- [x] T110: Decision and sources for the Space (ephemeral disk, sleep, what a restart
  loses). Done when: `docs/DECISIONS.md` and `docs/SOURCES.md` have them, re-read today.
  Result: decision in docs/DECISIONS.md ("The demo runs on a Hugging Face Docker
  Space"); Space, Inference Providers, upload and dataset-config facts in
  docs/SOURCES.md, read 2026-12-16. The visitor-address header and billing after the
  credits are not documented; both handled conservatively.
- [x] T111: One container: `docker/space.Dockerfile`; `create_app(static_dir=...)`
  serves the site; client address from the proxy header for the rate limit. Done when:
  API tests and the Playwright journeys pass against the single container in CI.
  Result: `docker/space.Dockerfile` (user 1000, port 7860);
  `create_app(static_dir=..., client_header=...)` and the matching environment
  settings; `E2E_SINGLE=1 make web-e2e` runs the five journeys against one process
  (passed locally); CI job `space-image` builds the image and runs them against the
  container.
- [x] T112: `scripts/space_bundle.py` and `deploy-space.yml` (public repository): build,
  scan and upload the bundle. Done when: a push to public `main` updates the Space.
  Result: `scripts/space_bundle.py` (Space front matter, notice, only the files the
  image copies; refuses on any publication-check finding;
  `tests/test_space_bundle.py`) and `.github/workflows/deploy-space.yml` (after CI on
  main, or by hand; skipped until `ONCECALL_SPACE_ID` is set). 2026-12-18: run by hand
  (50286005884) uploaded the bundle; the Space answered `/api/health` 200 a minute
  later. Public push 0d22d84: CI, then `deploy-space` by itself (50288603685), success.
- [x] T113: Guided demo: landing page, three-step presets, side-by-side view, expiry
  note on the trace page. Done when: a Playwright journey sees two effects, then one.
  Result: `/tour/` (three preset runs side by side: 2 payments, 1, held), a "Run the
  60-second demo" button and four numbers on the landing page, the restart note on the
  trace page; new Playwright journey passes (6 of 6 locally, single process).
- [x] T114: Reviewer page `/review` and an architecture diagram; numbers only from
  `site.json`. Done when: it builds, and a test checks every number and link.
  Result: `/review/`: 2, 10 and 30 minute paths, four sections linking to files, an
  architecture sketch, CI jobs and test files from `site.json` (`oncecall site-data`
  adds `project`). Tests check every linked path exists and the facts come from the
  repository.
- [x] T115: `/api/stats`, uptime artifacts, `docs/OPERATIONS.md` for the Space, and a
  planned restart exercise with its review. Done when: each step was run once.
  Result: `/api/stats` (runs per day, scripted and live, spending; no addresses;
  tested); `uptime.yml` stores it with each probe; docs/OPERATIONS.md "Hugging Face
  Space"; restart exercise run locally and written up
  (docs/exercises/2026-12-16-restart.md), to repeat on the Space after H17.
- [x] T116: `space-e2e.yml`: the journeys against the Space. Done when they pass;
  closes T074 and unblocks T090.
  Result (2026-12-18): `.github/workflows/space-e2e.yml` (after each deploy and by hand;
  matrix: the Space alone, and Pages calling the Space). Journey paths made relative to
  `E2E_SITE_URL`. Run from this session against the live deployment: 8 passed, 1
  skipped (live model off) on each target; locally `make web-e2e` 8 passed. First run
  in the public repository after the deploy of 0d22d84 (50288655927): Space 8 passed,
  Pages 8 passed.

## M13. Adoption tools

- [x] T120: `oncecall check --preset`, `--json` and `--report FILE` (Markdown or HTML).
  Done when: tests cover each, and the report of the world's modes matches the table.
  Result: `--preset payments|orders|email` (packaged in `oncecall/check/presets/`),
  `--json`, `--report FILE` (.md or .html; `oncecall.check.report`).
  `tests/test_check_report.py`; `make clean-install` checks the preset and report from
  the installed wheel.
- [x] T121: GitHub Action (`action.yml`, composite). Done when: a CI job uses `./`
  against the world, passes in `keys` mode and fails as expected in `lookup_only`.
  Result: 2026-12-16: action.yml (composite); CI job `action` passed (keys passes,
  lookup_only with strict fails as expected, report in the job summary).
- [x] T122: Practice servers on the Space, one world per sandbox id, with limits. Done
  when: `oncecall check --url <practice address> --preset payments` gives the local
  world's table in every mode (in-process test; deployed check after H17).
  Result: 2026-12-17: `oncecall.api.practice`; `tests/test_practice.py` runs `oncecall
  check --url <practice> --preset payments` over real HTTP and gets the local world's
  result in all four modes; limits tested with a fake clock; a Playwright journey
  makes a sandbox and reaches it. Deployed check waits for H17.

## M14. Dataset and results explorer

- [x] T130: `oncecall dataset build`: JSONL per config and a data card. Done when:
  counts equal `site-data` and the publication scan is clean.
  Result: 2026-12-17: `oncecall dataset build` (`oncecall.dataset`, `make dataset`):
  five configs (audit, frameworks, libraries, replication_episodes, replication_calls;
  the stored episodes hold tool calls, so the per-turn config is per call) and a card
  with the Hub `configs:` YAML. `tests/test_dataset.py`: counts equal `site-data`; a
  planted blocked name stops the build.
- [x] T131: Upload to the dataset repository. Done when: the Hub viewer shows every
  config and the README and site link to it.
  Result (2026-12-18): `.github/workflows/publish-dataset.yml` (by hand: build, upload
  to `ONCECALL_DATASET_ID`, then `scripts/dataset_check.py` on the Hub). Local build:
  five configs, 856 KB, `dataset-check: SAME`, no blocked name. First upload by the
  owner (run 50290159225, Hub commit daa6721): the Hub viewer lists all five configs,
  none failed, rows 50, 57, 65, 1,866 and 768 as built. Links: `[project.urls]` in
  `pyproject.toml` (one place), the README, `/results` and `/explore` (from
  `site.json`), checked by `tests/test_readme.py` and journey 5.
- [x] T132: Explorer page `/explore` from a precomputed `web/data/cube.json`. Done
  when: cube totals equal the report tables and a Playwright journey passes.
  Result: 2026-12-17: `/explore` reads `web/data/cube.json` (2,160 precomputed cells
  over round, model, framework, failure, protection and task type; `site.cube()`).
  `tests/test_explore.py`: every report-table cell and the site total agree with the
  cube; a Playwright journey looks up two cells. Narrowed: the episode list links to
  the dataset's `replication_calls` instead of a trace viewer (the replication
  transcripts are not served as static files).
- [x] T133: `make dataset-check` recomputes the README numbers from the published
  files. Done when: it passes once against the Hub (after T131).
  Result: 2026-12-17: `make dataset-check DATASET_ID=owner/name`
  (`scripts/dataset_check.py`) recomputes the README numbers from the published files;
  tested against a local build. Against the Hub 2026-12-18: `dataset-check: SAME as
  the repository`, in the upload workflow and again from this session.

## M15. Live open-model mode and an open-model round

- [x] T140: Inference Providers sources; models, providers and prices chosen and
  recorded; the billing question answered. Done when: `docs/SOURCES.md` and
  `docs/COSTS.md` have them.
  Result: 2026-12-17: model list read from the router (`GET /v1/models`); choices,
  prices and the worst cases in `docs/COSTS.md`; facts in `docs/SOURCES.md`. Billing
  past the included credits: needs purchased credits per the page, behaviour at zero
  credits not documented, so live mode stays off until H18.
- [x] T141: Live runner `src/oncecall/api/live.py` with its caps. Done when: stub tests
  cover the daily cap, the per-run ceiling, a time-out and a bad tool call.
  Result: 2026-12-17: `oncecall.api.live` (Chat Completions to the router; the
  playground agent is pluggable, same world, fault and protection).
  `tests/test_live.py` with the stub model over HTTP and fake transports: per-run
  ceiling, request limit, a time-out counted at its worst case, three kinds of bad
  tool call, the daily cap in the app, off without a token.
- [x] T142: "Live model" switch and tour step on the playground. Done when: a
  Playwright journey passes with the stub, and the switch is hidden without a token.
  Result: 2026-12-17: playground switch with the model name and runs left; a fourth
  tour step with a time-out; both hidden while live mode is off. Journeys: off (no
  switch, 503) and on with the stub model (`scripts/live_stub.py`, `E2E_LIVE=1`), the
  latter also in the CI `space-image` job.
- [x] T143: Open-model round prepared: `bench/bench-open.toml`, runner support for a
  second provider, pre-registration addendum, estimate, workflow option. Done when: a
  dry run passes and nothing paid has run.
  Result: 2026-12-17: `bench/bench-open.toml` (two models, openai-agents adapter
  identical to round 1, caps 1.00 USD and 512 episodes); runner: per-model `id`,
  `base_url`, `key_env` (`runner.model_env`); `bench compare --models`; addendum in
  `bench/PREREGISTRATION.md`; `bench.yml` option with `ONCECALL_HF_TOKEN`; dry run of
  8 episodes with the stub passed (model ids with the provider reached the adapter).
  Nothing paid has run.
- [!] T144: Open-model round, run and report. Done when: the pilot is checked against
  its stop rule and `docs/REPLICATION.md` has the tables. BLOCKED(needs H18)

## M16. ML add-on: rephrased repeats

- [x] T150: Pair set from stored traces with provenance, split by task type. Done
  when: `oncecall rephrase pairs` rebuilds it to the same file.
  Result: 2026-12-17: `oncecall rephrase pairs` ->
  `audit/results/rephrase-pairs.jsonl` (895 pairs, labels from the benchmark goals,
  task types kept whole per split); `tests/test_rephrase.py` rebuilds it byte for
  byte. Intended repeats in the task list: none (no task has two goals on one tool).
- [x] T151: `docs/REPHRASE.md`: methods, metrics and the shipping rule, written before
  the test split is looked at. Done when: committed before T152's first run.
  Result: 2026-12-17: `docs/REPHRASE.md` committed before any method ran. It records
  that all 255 same-effect pairs have identical arguments, so the expected outcome
  (nothing ships) is stated in advance.
- [x] T152: Evaluation in a throwaway environment (`make rephrase-eval`). Done when:
  `audit/results/rephrase.json` and the report rebuild to the same numbers.
  Result: 2026-12-17: `make rephrase-eval` (offline, pure Python on stored pairs)
  writes `audit/results/rephrase.json`; the test rebuilds it and checks the table in
  `docs/REPHRASE.md`.
- [x] T153: Integrate what the result supports (`similar = "ask"`, held for approval,
  off by default), or report that nothing met the rule. Done when: tests and a
  simulator property pass, or the negative result is written up.
  Result: 2026-12-17: negative result written up in `docs/REPHRASE.md`: no method met
  the rule (every retry in round 1 repeated its arguments exactly; word overlap held
  24 of 501 different calls on the test split). Nothing integrated.

## M17. Wrap-up

- [x] T160: Public README (install line, Space, Action, dataset; rule 10). Done when:
  `tests/test_readme.py` covers the new numbers.
  Result: 2026-12-17: README "Try it" (install from the repository, Action, demo site
  with explorer and practice servers, dataset; what is not deployed or uploaded says
  so) and the web section; `tests/test_readme.py` checks that each named thing exists.
  No new numbers.
- [x] T161a: Study pages for M11 to M16. Done when: `tests/test_study.py` covers them.
  Result: 2026-12-17: `docs/study/milestones/M11.md` to `M16.md`; the test now reads
  two-digit milestones (M9, M10 and M17 have no page).
- [!] T161b: The first monthly uptime and cost report (T090). Done when: it is written
  from a month of `uptime.yml` artifacts and the billing page. Split from T161: it needs
  the deployed Space. BLOCKED(needs H17)
- [x] T162: Session summary in `docs/PROGRESS.md`: what is live, what waits for whom.
  Result: 2026-12-17: session summary in `docs/PROGRESS.md` (what is done, what waits
  for whom); older done-log lines moved to `docs/progress-archive.md`.

## M18. Launch: honest results, safe reports, install, first result (docs/LAUNCH_PLAN.md, approved 2026-12-17)

Order (third issue, 2026-12-17): done first: T187, T182, T183, T170, T184, T172,
T173, T185, T174 to T179, T188. Then: T189, T190, T194, T101 to T103 (T193 not needed). After H7: T171. After the launch: T191, T186, T192; T180 and T181 only
if their conditions hold.

Where new work goes: pull requests 1 to 3 are merged (2026-12-17). Each change goes on
a branch of `oncecall-dev`, through a pull request into `main`, and then to the public
copy by the routine of T103. Launch gate in `docs/DECISIONS.md` ("Launch gate", changed by
the third issue).

- [x] T187: Keep the private tree out of the public repository. After H14 GitHub no
  longer redirects the old address, so a clone made before the rename would push to the
  public repository. `scripts/check_remote.py <remote>` looks at the tree to be pushed
  and at the push target: a tree that holds a file the export never produces
  (`audit/export.toml`, `docs/HUMAN_TODO.md`) may go only to a private repository; the
  script asks GitHub and fails when the target is public, and also when the answer
  cannot be read. The push step in `AGENTS.md` and `docs/PUBLIC_COPY.md` runs it first;
  a job that runs only when the repository is public fails and opens an issue if a
  pushed tree holds one of those files; `docs/OPERATIONS.md` gets the response (make the
  public repository private at once, then delete it and create it again from the
  export). H14 gets its steps in a fixed order. Done when: tests cover the script with a
  stubbed answer (private, public, unreadable) and both kinds of tree, and the export
  contains the job. (Text of the second issue, 2026-12-17.)
  Result: 2026-12-17: `scripts/check_remote.py` (`make check-remote`), run before every
  push (`AGENTS.md`, `docs/PUBLIC_COPY.md`); before H14 it accepts `oncecall` only while
  GitHub confirms it is private. Job `private-tree-guard` (public repository only) fails
  and opens an issue. `tests/test_check_remote.py`: both names, both trees, the markers
  equal the export's exclusions, and an export of this tree holds the job and no private
  file. H14 has its steps in order.
  Second issue (2026-12-17): the script asks GitHub for every target, `oncecall-dev`
  included, and takes the remote as an argument; tests stub the answer (private,
  public, unreadable) for both names and both trees. The guard's issue and
  `docs/PUBLIC_COPY.md` give the owner's response instead of a history rewrite.
- [x] T182: Four outcomes for `check`, highest first: ERROR (exit 2: invalid config or
  the run could not execute), FAIL (1: a claim of safety disproved or a key that did not
  hold; with `--strict` also a repeat without a key), INCONCLUSIVE (3: a required round
  gave no evidence: `no_effect`, `error`, a tool without a probe), PASS (0). Split
  `not_checked` into "does not apply" and "no probe"; a tool with `optional = true` never
  makes a run inconclusive. The same values in `--json`, the reports, the Action and the
  presets. Done when: tests pin the exit code of each case (all probes wrong 3, server
  down 2, false hint 1, clean 0); the Action's CI job shows `inconclusive` for a
  deliberately wrong probe; `docs/AUDIT.md` regenerates unchanged.
  Result: 2026-12-17: `mcp_check.outcome` and `EXIT_CODES`; verdicts `no_probe` and
  `not_applicable` replace `not_checked` for new runs (stored rounds keep it);
  `optional = true`; config errors and a run that cannot execute exit 2 (also as JSON).
  `--json`, Markdown and HTML reports, the README table and the Action's `result`
  output carry the four values; `assert_retry_safe` fails without evidence.
  `tests/test_check_outcomes.py` pins 0, 1, 2 (server down, three invalid configs) and
  3 (all probes wrong, a failing probe, no probe). CI job `action` expects
  `inconclusive` for `docs/examples/check-wrong-probe.toml`. `oncecall audit --report
  --round round3` rebuilds `docs/AUDIT.md` unchanged.
- [x] T183: Reports safe to share. Remove user, password and query string from
  addresses; print only the program name of a stdio command unless `--show-command`;
  mask values of arguments whose names look like secrets (token, key, secret, password,
  authorization) in tool arguments and notes; `schema_version` in the JSON and a
  committed JSON Schema. Done when: a test with a credential in the address, in the
  stdio command and in a tool argument finds none of them in the Markdown, HTML or JSON
  output, and the JSON validates against the schema.
  Result: 2026-12-17: `oncecall.check.redact` (address, stdio program, secret-looking
  argument names and their values anywhere, credential-shaped text in notes and
  errors); the reproduce command is rebuilt from the options, never from `argv`;
  `--show-command`; `--report x.json`; schema `check/schema/check-report-1.json`
  (package data). `tests/test_check_redact.py`: a password and query token in the
  address, a token in the stdio command and one in a tool argument appear in none of
  the six outputs (stdout JSON and three report formats), and every JSON validates
  (`jsonschema`, already in the lock through `mcp`, used in tests only).
- [x] T170: Installable anywhere. `mcp` as the widest range that passes (SDK changelog
  read first); ranges for the extras, exact pins stay in the lock file; authors (H15),
  classifiers, keywords, links, `py.typed`. What `check`, `demo`, `init`, `reproduce`
  and the presets need at run time lives in `src/oncecall/` and loads with
  `importlib.resources`; commands that need a checkout exit 2 with one sentence when run
  from a wheel. Done when: a CI job builds the wheel, installs it outside the checkout
  with the lowest and the newest allowed `mcp`, runs `oncecall --help` and `oncecall
  demo`, and imports `oncecall.testing.assert_retry_safe`.
  Result: 2026-12-17: `mcp>=2.1.0,<3` (2.0.x fails, 2.1.0 passes all tests; decision
  recorded), extras as ranges, lock unchanged at 2.3.0; authors placeholder for H15
  (publish check lists it), classifiers, keywords, links, `py.typed`. `oncecall.resources`
  (one repository root, package data in a wheel: audit targets and the published round
  by `force-include`); `audit`, `site-data`, `dataset`, `rephrase`, `bench` and
  `frameworks` exit 2 with one sentence from a wheel (`tests/test_resources.py`). CI job
  `package` runs `make clean-install` with `mcp` 2.1.0 and the newest: `--help`, check
  with a preset, `assert_retry_safe` import, package data, `audit` refused, and
  `oncecall demo` (added with T184).
- [x] T184: `oncecall demo`: no config, no network, no second terminal. The bundled
  simulated service, the payments preset without and with the proxy, both results side
  by side (two payments, then one). Done when: `uvx oncecall demo` from the wheel
  finishes in under 30 seconds on a clean machine and a test pins its output.
  Result: 2026-12-17: `oncecall demo` (`src/oncecall/demo.py`): world, payments preset
  and proxy in one process; payments counted in the service's record: without the
  proxy 2 then 1, through it 1 and 1; `check --strict` fail and pass. 0.1 s of work;
  `tests/test_demo.py` pins the table. `make clean-install` runs it from the installed
  wheel and as `uvx --from <wheel> oncecall demo` with an empty cache: 6 s locally
  (limit 30 s, enforced in CI job `package`).
- [x] T171: Release pipeline (this carries out T085). On PyPI the package is
  `oncecall-mcp` since 2026-12-20 (PyPI refuses `oncecall`; command unchanged,
  docs/DECISIONS.md). Rehearsal 2026-12-20 (run 50674901053, second attempt after the
  owner fixed the TestPyPI publisher): `oncecall-mcp` 0.0.1 on TestPyPI (wheel and
  sdist), installed from there in a clean container, `oncecall demo` printed 2 payments
  without and 1 with oncecall. Action pins all current; version set to 0.1.0. The
  agent's push of the tag was refused by this session's GitHub proxy (403, a policy
  denial; not retried, no other route). So `release.yml` gained a one-click release:
  Run workflow with "release" ticked tags the version on main and dispatches the run on
  the tag (actionlint 1.7.12 clean). Done 2026-12-20: 0.1.0 on PyPI and as a GitHub release (run 50678805154), installed from
  PyPI in a clean container. `release.yml` in the public copy:
  build, publish with PyPI Trusted Publishing (no token), GitHub environment `pypi` so
  every release needs the owner's click; TestPyPI rehearsal first; one version source;
  checksums in the release notes; a job after the release installs from PyPI in a clean
  container. Third issue: the publishing action uploads PyPI attestations by default
  with Trusted Publishing (re-check): leave them on and say in the release notes where
  PyPI shows them; if the owner switched on Zenodo (H30) the release gets a DOI, and its
  badge is added only after the DOI exists. The actions of `release.yml` are pinned
  first (T194); the job after the release records how many seconds the install and
  `oncecall demo` took, and the README states a time only from that record; the
  README's Action example then names the release's commit id beside its tag. Done
  when: `uvx oncecall@0.1.0 demo` works on a clean machine, and only then the README
  shows the install line. BLOCKED(needs H7)
  Prepared 2026-12-17: `.github/workflows/release.yml` (build with `make check` and the
  clean install; TestPyPI then an install from it; on a tag `v<version>` PyPI after the
  owner's approval, a GitHub release with SHA-256 sums, `uvx oncecall@<version> demo` in
  a clean container), `scripts/release_version.py` (one version source; refuses the H15
  placeholder), an sdist of 126 KB that builds the same wheel, `docs/RELEASES.md`, and a
  test that keeps a PyPI install line out of the README until a verified release. Not
  run: it needs H7 and H15, and the public repository.
- [x] T172: `oncecall init`: `initialize` and `tools/list` only, a draft
  `oncecall.toml` (one `[[tool]]` per tool not marked read-only, arguments from the input
  schema with `{tag}`, a probe proposed by name pairing, `TODO` where none can be
  proposed, a header that says to use a test instance). `check` refuses a config with a
  `TODO` (exit 2, lists them). Done when: on the bundled practice server `init` then
  `check` runs with no manual edit, and `docs/INIT.md` has a computed table for the 13
  audit targets against `audit/targets/*.toml`.
  Result: 2026-12-17: `oncecall init` (`src/oncecall/init.py`): `tools/list` only; `check`
  refuses a config with `TODO` (exit 2, listed). On the practice servers (payments,
  orders, e-mail; over HTTP) `init` then `check` passes with no edit
  (`tests/test_practice.py`); unit tests in `tests/test_init.py`. `docs/INIT.md`: method
  written first, tool lists recorded from the 13 targets (`scripts/init_eval.py
  --record`, `audit/results/init-tools.json`; qdrant could not start here, its model
  host is not reachable), table computed and checked by a test. First result: 49 of 49
  audit cases covered, 106 fields edited, 2 of 22 tool probes named right, 27 probes
  read files or commands.
- [x] T173: `oncecall reproduce <target>`: the audit targets as package data, the pinned
  server in a temporary home, the row and whether it equals the published row; `--list`
  shows what each needs. Done when: public CI reproduces two light targets from a wheel
  and the rows equal `docs/AUDIT.md`.
  Result: 2026-12-17: `oncecall reproduce` (`src/oncecall/reproduce.py`): the targets and
  the published round from package data (T170), the audit's runner with a temporary
  home always, exit 0 equal, 1 differs, 2 not run (a missing program or service named).
  `scripts/reproduce_wheel.sh filesystem sqlite` from the wheel outside the checkout:
  both rows equal `docs/AUDIT.md` (locally, with network); CI job `reproduce` runs it
  on every push (exported). `tests/test_reproduce.py` covers the comparison offline.
- [x] T185: A first page that does not depend on the Space: the static export also on
  GitHub Pages of the public repository, built with `basePath` `/oncecall/` and
  `NEXT_PUBLIC_API_URL` pointing at the Space; the API allows that origin; the tour and the
  playground play a recorded run (labelled "recorded") when the API does not answer
  within a few seconds, and switch to live when it does. Done when: with the API stopped
  every page loads and the tour plays its recorded run (Playwright journey); with the
  API up the journey of T113 still passes. Publishing to Pages waits for H27.
  Result (2026-12-17): `web/data/recorded.json` (all 108 scripted runs, built by
  `oncecall site-data` with the API's function; a test keeps them equal to live runs);
  `web/lib/api.ts` waits 4 s, plays recorded runs labelled "recorded" with a "waking"
  note, asks again every 10 s; `.github/workflows/pages.yml` (public repository only;
  first publish waits for H27); the Space allows the Pages origin. Offline journey
  (`E2E_OFFLINE=1 make web-e2e`, export under /oncecall/, an API that never answers)
  3 passed; T113 journeys with the API up 8 passed, in both local modes and live-stub.
  Published 2026-12-18 (H27): https://jashd12.github.io/oncecall/ ; home, tour,
  playground, method and results load in Chromium with no failed request; with the
  Space not answering, the tour's "Run all three" plays the recorded runs (payments
  made 2, 1, held).
- [x] T174: First screen of the README (extends T160). Order: one sentence (proposal: "Did
  your AI agent just run that action twice? Test whether an interrupted tool call is safe to
  retry."); a 20-second terminal recording made by a script from a real run (never edited by
  hand); `uvx oncecall demo`; one command against the practice server; `init` for your own
  server; the three computed numbers; what it does not promise; links to the tour, guide and
  audit. Badges: CI, PyPI, Python, licence, Space. Show `assert_retry_safe` as the
  quickstart for tests. Done when: the existing test that checks README numbers also covers
  the new block, and a scripted run in a clean container, using only the commands printed in
  the README, reaches a result table in under five minutes (written to `docs/PROGRESS.md` as
  a scripted run). The two timed trials by people who never saw the project are the owner's
  (H29); an agent's own run does not stand in for them.
  Result (2026-12-17): first screen with CI, Python and licence badges (a test ties
  them to `pyproject.toml`), the sentence, `docs/media/terminal.svg` and `.cast` made by
  `scripts/record_terminal.py` from a real run (a test reruns the commands and compares),
  `uvx ... oncecall demo` and a check of the practice server, `init`, `assert_retry_safe`,
  the three generated numbers (the proxy overhead moved to its own generated line), what
  it does not promise, links to the audit and the method. Scripted run
  (`make readme-trial`, CI job `readme-trial`): 6 s from container start to the table.
  It found that `uv tool install` leaves `oncecall` off the PATH in a fresh container, so
  the first screen uses `uvx`. Waiting for what does not exist yet: the PyPI badge and
  `uvx oncecall demo` (T171, `docs/RELEASES.md`), the Space badge and the tour link
  (H17, H27), the guide link (T175), the two trials by people (H29).
- [x] T175: Field guide "Make a write tool safe to retry" (`docs/guide/`, page
  `/guide`): seven patterns, each with a failing and a fixed example server (at most 40
  lines) in `examples/`, both run by `oncecall check` in CI; three integration paths; a
  box on what the MCP specification says about retries. The owner writes the wording
  (H22). Done when: every example passes or fails as declared in CI and the page builds.
  Result (2026-12-17): `examples/guide/` (seven patterns, 14 servers of 17 to 34
  lines, `guide.toml` with the declared results), `scripts/guide_examples.py`
  (`make guide-examples`, CI job `guide-examples`): all 14 as declared. The fact
  skeleton `docs/guide/README.md` with the specification box (2026-07-28, read from
  its source) and the page `/guide` (both journey modes pass). The prose waits for
  the owner (H22); the AWS article could not be read here and is listed to re-check.
- [x] T176: Badge for the Action, made from `--json`: what was seen ("0 of 6 repeat", or
  "inconclusive" in grey), never "safe". Done when: the public README shows a badge
  produced by the repository's own CI run against the practice server.
  Result (2026-12-17): `oncecall check --badge FILE` (`src/oncecall/check/badge.py`,
  from the `--json` document): "N of M repeat" over the rounds with evidence, red on
  fail, amber when a keyless retry repeated, green when none, grey "inconclusive" or
  "error"; never "safe". The Action has a `badge` input. The README shows
  `docs/media/check-badge.svg` (the practice payments server with keys: "1 of 2
  repeat"); CI job `action` produces it with the Action and fails if it differs from the
  committed file. It reaches the public README with the first public push (H14, H16).
- [x] T177: Community targets and hygiene: contributed targets in `audit/contrib/` and a
  second, labelled table computed only by `audit.yml`; a false hint in one is a finding
  (14 days); `CONTRIBUTING.md` ("add your server in one file"), `SECURITY.md`, issue
  forms, five drafted "good first issue" texts. Done when: one sample contributed target
  runs end to end and the export guard accepts the new files.
  Result (2026-12-17): `oncecall audit --contrib` runs `audit/contrib/*.toml` as round
  `contrib` (`audit/results/contrib.json`); `docs/AUDIT.md` shows it as a second table
  after the selected round, never in its summary (`audit.render_contrib`). A target with
  a false hint is withheld until `audit/disclosure.toml` allows the name 14 days after
  the report was sent, judged at the round's date (`audit.may_name`). `audit.yml` has a
  `contrib` job and a manual "only contributed" run; the results come only from there.
  The sample target is the practice orders server in `lookup_only` mode: a lost response
  to `redeem` repeats (`tests/test_audit.py`, end to end, 1 s). `CONTRIBUTING.md` "Add your
  server in one file", issue forms (bug, add a server, security link), `SECURITY.md` as
  it was. Five good-first-issue drafts in `outreach/` (private; the export now leaves
  out whole folders, `exclude_dirs`, tested). Export READY with the new files.
- [x] T178: Upstream pack, private (`outreach/upstream/`, never exported): one note per
  audited server with a repeat, a comment draft for the MCP specification issue on
  lost-response retries, a draft retry scenario for the conformance suite. Not for the
  two libraries under H12. Done when: the drafts exist and a script confirms each number
  against `web/data/site.json`. The owner sends them (H23).
  Result (2026-12-17): `outreach/upstream/` (private): ten server notes, one per server
  with a repeated case in the published round, each from the tool's code at the audited
  version (where it writes, what argument would let a retry be recognised, the
  smallest change; two already have one: a checksum precondition and a caller-supplied
  `_id`; three forward SQL, so the fix is in the caller's SQL); where each project takes
  contributions (one takes issues only, one wants an issue first and a CLA, one is
  archived and is not sent). A comment for the specification issue with the audit and
  framework numbers, and the observation that the "re-issue with a new request ID"
  MUST is in the 2026-07-28 changelog but not on its transport page. A conformance
  issue draft (their guide asks for an issue first) proposing one client scenario with
  two checks, conditional on that sentence being normative. `scripts/draft_numbers.py`
  (`make draft-numbers`, also in `make check`) confirms every number against
  `web/data/site.json`, that the notes match the repeated cases exactly, and that the
  two libraries under H12 are not named. Sending: H23.
- [x] T179: Launch kit, private (`launch/`), and the H9 entry: drafts for the posts and
  curated lists, a short FAQ, `docs/RELATED_WORK.md` refreshed (SafeSink placed), a
  60-second recording of the tour made by the Playwright journey, a launch-day
  checklist. Done when: every number in the drafts is script-checked and H9 lists the
  posts in order.
  Result (2026-12-17): `launch/` (private): Show HN title and first comment, r/mcp,
  LinkedIn, an MCP channel message, two newsletter submissions, curated-list entries
  with each list's rules as read from its repository (awesome-mcp-devtools now;
  awesome-python-testing only after a release and outside users; awesome-mcp-servers
  not proposed: it needs a third-party listing), a FAQ for the five objections plus
  SafeSink, a launch-day checklist. The posting rules of the venues could not be loaded
  here and are marked as unread. `scripts/draft_numbers.py` checks every number in
  `launch/` against `web/data/site.json` (positions kept, so overlapping claims work).
  `docs/RELATED_WORK.md`: SafeSink placed (annotation checker with an ambiguous-result
  retry mode; the "no checker for one's own server" gap narrowed accordingly), and the
  re-issue sentence attributed to the changelog. The tour video (63 s, 1280x720) is
  made by `make tour-video` (`web/e2e/tour-video.spec.ts`, real simulated runs).
  H9 lists the posts in order.
- [ ] T186: Reference service in Java (after the launch; the owner writes the service,
  H26): Docker Compose, Testcontainers wiring, `oncecall.toml`, a CI job with
  `duplicate_delivery` and `late_commit` against naive, naive behind the proxy, and safe;
  a computed table. If T191 exists, the safe variant must pass its two rounds (third
  issue). Done when: CI shows naive fail and safe pass under both faults, the proxy row
  is published as found, and the guide links it.
- [ ] T180: Formal model (optional; only if the owner writes its core, H24):
  `formal/OnceCall.tla` with TLC in CI, invariant "at most one effect" where the protocol
  claims it, one mutant per seeded simulator bug. Done when: `make formal` passes in CI
  in under five minutes, every mutant fails on the expected invariant, and
  `docs/FORMAL.md` maps model actions to code.
- [ ] T181: Optional, after launch, only if the two timed trials of H29 stay above five
  minutes: `check --auto`, a state fingerprint through the server's own read tools
  before and after the repeat. Method and shipping rule written before any
  measurement; agreement with the 50 hand-probed cases published as found; it may say
  "repeat seen", never "safe". `docs/INIT.md` records that `init` named 2 of 22 probes
  right on the audited servers, so this task is the answer if the trials show that
  writing probes is what takes the time.
- [x] T188: Weekly traffic record for the measures (owner item H28): GitHub keeps views,
  clones and referrers for 14 days only. Done when: a private weekly job merges the
  four traffic endpoints into a file that keeps every day, records nothing without the
  token, and stays out of the public copy.
  Result (2026-12-17): `scripts/traffic.py` (standard library only) and
  `.github/workflows/traffic.yml` (branch `traffic`, left out by `audit/export.toml`).
  Endpoints and the token permission ("Administration: read") read from GitHub's own
  description and docs source; a real fetch of this repository's traffic merged twice
  on one day gives the same file; the workflow's branch logic was run against a local
  remote (first run starts the branch, the second adds to it). Tests:
  `tests/test_traffic.py`. Not run on GitHub yet: a manual run needs the workflow on
  the default branch (dispatch answered 404 from this branch). Waits for H28 to record
  anything.
- [x] T189: What each neighbouring tool checks (before the launch; documents only).
  `docs/RELATED_WORK.md` names three small libraries as not yet checked and does not know
  `brianhliou/mcp-retry-repro` (four reproductions of duplicate execution; in one, LangGraph's
  default retry policy runs the tool three times after an error raised once the tool had
  returned) or the client-key experiment reported in the open specification issue. Do: read
  each at a pinned commit (README, tests, one run where it installs) and place it in
  `docs/RELATED_WORK.md`. Add one table, in the lower half of the README and on the site,
  "What each tool checks", with a row for oncecall, SafeSink, IdempotencyBench,
  mcp-retry-repro, the MCP Inspector and the official conformance suite, and these columns:
  what it tests (servers, clients, models); whether it counts effects in the backend's own
  state; which faults; whether it runs in CI; whether it ever says "safe"; licence; last
  release. Every cell comes from a file or a run noted in `docs/SOURCES.md`. Say plainly
  what the others do that oncecall does not. Not for the two libraries under H12 (rule 7).
  If the LangGraph reproduction is a fault that round `frameworks1` did not have, T190 adds
  it. Addendum: `docs/RELATED_WORK.md` also gets one paragraph, outside the table, on
  τ-bench (arXiv 2406.12045). Its repository's README was read: it reports how often the
  same task succeeds in one to four repeated trials. That it judges an agent by the state
  of the database at the end of the task is from memory of the paper: read it first. It is
  the same idea as counting effects in the backend's own state, but it tests models on
  tasks and injects no transport fault. Done when: the table's links and dates are checked
  by the test that checks README numbers, and `launch/faq.md` points to the table for "how
  is this different".
- [x] T190: Does a version change alter what a lost response does? Measure first.
  `audit/frameworks/frameworks.toml` pins one package set per framework, and round
  `frameworks1` (57 cases, 9 with a repeated effect, all with a retry option on) holds one
  version pair: the MCP Python client 2.3.0 raises an error after a lost response, 1.30.0
  gives no answer within 1,200 seconds. That is a difference in what the caller sees, not
  yet in effects. Do: write `audit/frameworks/ROUND2.md` before any run. It declares: per
  framework two more released versions chosen by rule (the newest release on the day, and
  the newest release at least six months older that still installs with the driver); the
  same options and faults; the extra fault of T189 if it is new; a scripted model, so no
  model calls and no cost. Run `frameworks2` with `src/oncecall/frameworks.py`; publish the
  table and a section "what changed between versions" in `docs/FRAMEWORKS.md`, as found.
  Rule declared in the same file: the command `oncecall compare` is built only if at least
  one framework shows a different number of service calls or effects between two versions
  under the same option and fault. If it is built: `oncecall compare --base <packages or
  lock file> --candidate <the same> --preset payments` runs both package sets in throwaway
  environments and prints one table (calls, effects, what the caller saw; new, gone, same).
  Exit codes as in `check`: a new repeat is 1, missing evidence is 3. It installs only the
  packages named in the two files from the configured index and never runs code from the
  project that supplied them. 100 paired runs of an unchanged set must show no difference.
  Done when: round 2 is published and `docs/DECISIONS.md` records what the rule gave; if
  the command is built, CI holds one seeded control (a retry option changed on purpose,
  labelled synthetic) that it reports as new.
  Result (2026-12-17): `audit/frameworks/ROUND2.md` committed before the run; round
  `frameworks2`, 136 cases, no difference between versions in calls or payments, the
  control equal to round 1; `oncecall compare` not built (`docs/DECISIONS.md`). The
  added fault `error_after_return` repeated the payment under every LangGraph retry
  policy. Published in `docs/FRAMEWORKS.md`, "Round 2".
- [x] T194: Workflow actions pinned to commit ids (new in the addendum; before the first
  release; with T190 on the third pull request). The ten workflows and `action.yml` call
  eight outside actions by tag and none by commit id: `actions/checkout`,
  `actions/setup-python`, `actions/setup-node`, `actions/upload-artifact`,
  `actions/download-artifact`, `actions/upload-pages-artifact`, `actions/deploy-pages` and
  `pypa/gh-action-pypi-publish`. `release.yml` holds the right to publish to PyPI. GitHub's
  guidance (documentation source, read 2026-12-17): "a tag can be moved or deleted if a bad
  actor gains access to the repository storing the action"; a full commit id cannot. Such
  tags do move: on 17 December `v7` of `actions/checkout` pointed to release 7.0.1, not to
  7.0.0. Do: for each action take the newest release under the major version in use (`git
  ls-remote --tags https://github.com/<owner>/<name>`; for an annotated tag the commit it
  points to; from the action's own repository, not a fork) and write `uses:
  <owner>/<name>@<40-character commit id> # v<x.y.z>` in every workflow and in
  `action.yml`, so that a user who pins the oncecall Action by commit id gets a fixed tree.
  Change no version on the way. A test in `make check` fails on any `uses:` line in
  `.github/workflows/` or `action.yml` that is neither a 40-character commit id nor a local
  path (`./`); it also runs inside the public copy. Updates: `.github/dependabot.yml` for
  the `github-actions` ecosystem, one grouped pull request a month, in the working copy
  only; add the file to the export's exclude list, because the public copy is never edited
  by hand (`docs/PUBLIC_COPY.md`) and a pull request opened there could not be merged.
  Dependabot rewrites a pinned commit id together with the version comment on the same
  line, and it raises no vulnerability alert for an action pinned by commit id (both from
  the same source): record that trade-off in `docs/DECISIONS.md`. Say in the pull request's
  description that merging the file switches the update pull requests on; the owner decides
  by merging, and without the file the pins are refreshed by hand at each release. Done
  when: the test is in `make check` and green in both trees, `scripts/publish_check.py`
  still prints READY, and `docs/SOURCES.md` lists each action with tag, commit id and date.
  Result (2026-12-17): eight actions pinned, `tests/test_action_pins.py` in both trees.
  The owner chose no Dependabot, so `.github/dependabot.yml` was removed; pins are
  refreshed by hand at each release with `scripts/action_pins.py` (`docs/RELEASES.md`).
- [x] T193: The public name in one place (only if the owner chooses a public name other
  than `oncecall`; before H14). First write the proposed change to H14 into
  `docs/HUMAN_TODO.md` and wait for the owner's answer. Then: the public address is read
  from one value in the export configuration; `pyproject.toml` (`[project.urls]`), the README
  badges and links, `basePath` in `web/next.config.mjs`, the Action examples,
  `docs/PUBLIC_COPY.md`, the checks in `scripts/public_export.py` and
  `scripts/publish_check.py`, and the private drafts in `launch/` and `outreach/` use it.
  H14 gets its short form: nothing is renamed; the owner creates the public repository
  under the new name; H7 and H27 name it. The package and the command stay `oncecall`.
  Done when: a test finds no link to the private repository's address in the exported tree,
  the Pages build of T185 loads under the new base path, and `scripts/draft_numbers.py`
  still prints OK.
  Result (2026-12-18): not needed. The owner created the public repository as
  `JASHD12/oncecall` (H14), the name every file already uses.
- [ ] T191: Key contract rounds (after the launch; release 0.2). Published rules for an
  idempotency key say more than "a retry does not repeat": the same key with different
  content must be refused, and a second request that arrives while the first still runs
  must not act twice (IETF draft "Idempotency-Key" header; the payment RFC of the Agentic
  Commerce Protocol; read both first, they are snippets here). `check` has the rounds
  "retry, same key" and each delivery fault with and without a key
  (`src/oncecall/check/mcp_check.py`). Add, for tools that take a key: (a) `concurrent,
  same key`: five calls with one key and equal arguments sent at once on separate
  connections; the effect must be counted once. A repeat is a failure. No repeat in 20
  tries is reported as "not seen in 20 tries", never as safe. (b) `same key, different
  arguments`: the second call changes one argument. Three outcomes: refused (pass); the
  first result returned as a success (reported as "answers success for different
  arguments", a failure only with `--strict`); a second effect (fail). Write the verdict
  rules into `docs/DESIGN.md` before the rounds run on the audit set. Raise the schema
  version of the JSON report (T183) and note the change. Done when: two practice server
  variants, with and without a unique constraint on the key, fail and pass round (a) in
  CI; the guide's key example passes both rounds; the exit codes of the existing rounds
  are unchanged; `docs/AUDIT.md` gains the columns only if an audited tool takes a key.
- [ ] T192: Retries that the protocol itself asks for (after the launch; only if the pinned
  SDK lets a client see them). In revision 2026-07-28 a server may answer a tool call with
  an "input required" result. The client then sends the original call again with the
  answers: "The JSON-RPC `id` MUST be different between the initial request and the retry",
  and "Servers for which a given `requestState` must be consumed at most once ... MUST
  enforce that invariant server-side" (pattern page on multi round-trip requests, read
  2026-12-17). Two ways to repeat an effect follow: a tool that writes before it asks, and
  a completion that arrives twice because the client re-issued it after a broken stream.
  Do: first find out whether `mcp` 2.x gives a client the input-required result and lets
  it send the completion. If not, write that into `docs/SOURCES.md` and the guide's
  specification box, and stop. If yes: a practice tool `transfer_with_confirmation` in a
  failing and a fixed variant; a config table `[tool.inputs]` for scripted answers; two
  rounds, `input retry` (after the whole exchange the effect is counted once) and
  `completion replayed` (the completion is sent twice; a second effect is a failure); an
  eighth guide pattern. Done when: CI shows the failing and the fixed variant, and
  `docs/SOURCES.md` quotes the two sentences with the date.

## M19. Site redesign for visitors (owner's request, 2026-12-18)

The site works but reads like a test page: plain text home, a disclaimer first on every
page, a header that overflows on phones, results as raw tables with internal ids, no
preview card when a link is shared. Owner's choices: a product landing page, project
only (no author block), changes made here and exported. Rules kept: every number from
`site.json` (new derived values in `oncecall site-data`), libraries anonymous, no new
dependency, the e2e test ids stay.

- [x] T195: Site shell and design system: tokens in `globals.css`, shared components
  (`web/components/ui.tsx`), sticky header with a menu that works on phones, footer
  with the notice and the licence, metadata with an Open Graph image, icon, robots,
  sitemap and a 404 page. Done when: no page overflows at 375 px and every page has a
  title, description and preview image (T200's test).
- [x] T196: Home as a landing page: hero with the install command, an animated
  before/after from the recorded runs, stat cards linked to their evidence, how it
  works, who it is for, how it was checked. Done when: the home journey passes and the
  numbers on it are all from `site.json`.
- [x] T197: Results that read at a glance: summary cards, a bar per audited server
  (`audit.servers` from site-data), a framework matrix, a library grid, the overhead
  bars, plain-word labels (`labels` from site-data). Done when: journeys 3 and 5 pass
  and `tests/test_site.py` checks the new fields against the results.
- [x] T198: The demo plays by itself: the tour runs its three cases on load (recorded
  while the API wakes, live once it answers) and ends on a large count per case. Done
  when: the journeys and the offline and video specs pass.
- [x] T199: The other pages with the shared components: playground, trace timeline,
  explore, guide, method, and the reviewer page labelled "Engineering". Done when: all
  journeys pass.
- [x] T200: Site quality gate: `web/e2e/layout.spec.ts` (no horizontal overflow at
  375 and 1366 px, title, description and `og:image` on every page) in the site's CI
  jobs, online and offline. Done when: it passes locally and in CI.

## M20. Interactive evidence (owner request)

- [x] T201: Mobile payment comparison, recorded trace inspector, complete episode explorer,
  case studies and engineering walkthrough. Verify all routes at both site roots and check
  the public export against the release inputs.
- [x] T202: Check each layout at seven sizes without loading the same route seven times.
  Require the real product notice on every route, including the hosted Space.

## M21. Right with real servers (version 0.1.1; found on 2026-12-21)

A review of 0.1.0 in front of servers that answer the way common MCP servers do found twelve
defects in the proxy, the decorator and the checker. Each one gets a failing test first and
a line in `docs/BUGS_FOUND.md`. The settings that avoid them until 0.1.1 are in the README's
proxy section.

- [x] T203: Conclude only what is known. An error answer is no longer proof that nothing
  happened (`error_means` defaults to `ambiguous`; `rejected_text` names the errors that are
  proof). A look-up says found, not found or unclear, and unclear is held. Arguments are
  checked against the tool's schema before anything is sent. A refused call can be
  corrected, in the proxy and in `@once`. Done when: none of these cases gives a second
  effect or a false success, and 5,000 seeds per mode show no violation.
  Result (2026-12-21): defects 1 to 4, 11 and 13 have regression tests (`tests/test_answers.py`);
  no violation in 5,000 seeds per mode with the new faults switched on.
- [x] T204: The proxy in front of a whole server: resources, prompts, instructions and all
  tool pages pass through; an error on one call no longer closes the shared connection; a
  server that is down is waited for. Done when: a test restarts a stdio and an HTTP server
  behind a running proxy.
  Result (2026-12-21): `tests/test_upstream.py`. Also: a server that needs a key can be used
  (`--header`, `--pass-env`), and a wrong address or config ends `oncecall proxy` with one line.
- [x] T205: What an operator needs: `pending` lists held calls with their tool, `approve` and
  `release` take a unique key prefix, approvals live in Postgres when the store does, old
  finished records can be purged (`retention_days`). Done when: `scripts/proxy_e2e.sh` holds,
  lists and releases a call with SQLite and with Postgres.
- [x] T206: The checker reads once more after the retry. If the answer changes with no call in
  between, the verdict is `error`, not `repeats`. All pages of the tool list are read. Done
  when: the audit has run again and every published row is confirmed or corrected. Result
  (2026-12-21, private run 50906440763): all 50 rows gave the published verdict again.
- [x] T207: The audited cases with the proxy in front, plan written first
  (`audit/PROXY_ROUND.md`). Done when: the result file is stored and shown with its limit (a
  second identical call on purpose is treated as a retry). Result (2026-12-21, private run
  50907120862, `audit/results/proxied1.json`, shown in `docs/AUDIT.md`): no repeat and no
  false success in 50 cases, each in two situations.
- [x] T208: After the first release: the row for 0.1.0 in `docs/RELEASES.md`, install lines
  from PyPI, the Action example pinned to a version, and 0.1.1 prepared with notes that say
  what 0.1.0 got wrong (H34). Done when: `uvx oncecall-mcp@0.1.1 demo` works. Done
  2026-12-31: release run 52875900065, and the demo ran from PyPI with an empty cache.

## M22. A clearer site

- [x] T209: Colours that meet the contrast rule, dark mode, and the other accessibility
  findings. Done when: an automatic check finds no violation on any page, on a phone and a
  laptop screen, light and dark.
- [x] T210: A shorter menu with the current page marked, and one page, `/try/`, that lists
  everything a visitor can try and says what works offline.
- [x] T211: A shorter home page (at most about 450 words), with a link to the builder's GitHub
  profile.
- [x] T212: The results as charts with their 95% intervals; the tables stay, folded and
  sortable.
- [x] T213: The other pages on phones, the practice command from PyPI, the logo in the preview
  image, and a check that every internal link resolves.
- [x] T214: The demo server under visitors: compression, caching, limits that forget idle
  clients, and a load test against a local container only.

## M23. You are the agent

- [x] T215: Six short rounds in which the visitor plays the agent after a time-out. Every path
  is played against the simulated services and stored by `oncecall site-data`. Done when: a
  test compares a fresh build with the stored file.
- [x] T216: The page `/decide/`: the service's record appears after the last move, next to what
  the recorded model did and what oncecall does. Done when: it works offline, by keyboard and
  with a screen reader.
- [ ] T217: Ready for the launch: the live checks pass, and the drafts name the new page.

## M24. Code base (after the launch)

- [ ] T218: The API in routers with typed answers, and TypeScript types generated from them.
- [ ] T219: The command line in modules, behind a snapshot test of every `--help`.
- [ ] T220: More gates in CI: complexity, coverage, ESLint, front-end unit tests, Python 3.13.

## M25. More to try live (after the launch)

- [ ] T221: Test your own agent: a practice bank that pays and then reports a time-out, with
  its record shown live, first without and then with the proxy.
- [ ] T222: Break the protocol: switch off one safety rule and watch the simulator find the
  schedule that pays twice; the same seed replays on the command line.
- [ ] T223: Check your own tools: paste a tool list and see which write tools can be retried
  safely. No call to any other server, nothing stored; also offline with `oncecall init`.
- [ ] T224: All recorded episodes of the replication, readable one by one in the explorer.
- [ ] T225: The live model in the playground. BLOCKED(needs H18)

## M26. Release 0.2.0

- [ ] T226: Release 0.2.0 (H36), the README and the engineering page point to the new pages,
  one study page per feature.
