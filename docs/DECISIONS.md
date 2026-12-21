# Decisions

## 2026-12-15: M1 world without MCP first
Context: the plan asks for the services as MCP servers, but the SDK choice (T004) is
open. Decision: build the world, ground truth and fault injector as plain Python with
a step clock, so the semantics are tested before any transport is added. Alternative:
start with an MCP server; rejected because it would fix the SDK before reading it.

## 2026-12-15: a fault applies to the first attempt only
Context: the interesting failure is the retry after an ambiguous first attempt.
Decision: later attempts go through normally. Multi-fault schedules come with the
simulator (M4).

## 2026-12-15: tooling
`uv` with a lock file; dev dependencies `pytest`, `ruff`, `mypy`. No runtime
dependencies yet. CI uses `actions/checkout@v7` and `actions/setup-python@v7`, the
majors another project of the maintainer recorded on 2026-11-12; re-check (T004).

## 2026-12-15: T004, build on the official MCP Python SDK; proxy library decided in M5
Context: the world's services must become MCP servers, and the checker an MCP client
that loses a response and re-sends. `mcp` 2.3.0 (MIT) serves both the 2026-07-28
stateless revision and the earlier session revision, offers an in-memory `Client` for
tests and per-call `read_timeout_seconds`. `fastmcp` 4.2.10 (Apache-2.0) adds
`create_proxy()` and a documented `on_call_tool` middleware; the official SDK's
middleware is marked provisional and it has no proxy helper.
Decision: the world servers and the checker use the official SDK (one dependency,
the reference implementation of the protocol, both revisions). The proxy (M5) is
decided then, with FastMCP the leading option because of its proxy and middleware.
Lost responses are injected by our own wrapper, since neither SDK offers it.
Alternatives: FastMCP everywhere (more features, but a second abstraction over the
SDK for the part that must stay closest to the protocol).

## 2026-12-15: LIMBO numbers corrected in the plan
The planning notes said models duplicate in 56% to 74% of episodes "when the outcome
cannot be read back". The abstract gives those rates for writes in flight or
redelivered, and 0.5% for a lost acknowledgement. B2 now says so.

## 2026-12-15: the world takes the idempotency key as a tool argument
Context: the plan lets a caller pass a key in the call's metadata. Decision: the
simulated servers accept an optional `idempotency_key` argument in modes that honour
keys, which is how many real APIs expose it and is simple to test. Metadata keys
come with the proxy (M5). Annotations are truthful by default; a flag makes a server
claim `idempotentHint` falsely, as a target for the checker.

## 2026-12-15: a test helper instead of a pytest plugin
Context: B11 asks for "a pytest plugin". Decision: a plain function,
`oncecall.testing.assert_retry_safe`, that works in any test runner; a plugin with
fixtures adds an entry point and gains little until users ask for it.

## 2026-12-15: round 1 starts with the official reference servers
Context: B8 asks for about ten servers chosen by a public popularity measure. Decision:
start with the three reference servers of the MCP project that have write tools and
run locally (filesystem, memory, git): they are what most server authors copy. The
others follow by a recorded measure (T031). Fetch and time are read-only and left out.

## 2026-12-15: state probes and an environment allowlist
A repeat is "the state after the retry differs from the state after the first call",
read by a probe (tool result, command output, or matching lines). This covers
operations that are idempotent by state, such as overwriting a file, which a counter
cannot. Target servers get only allowlisted environment variables (path, home,
proxy and certificate settings), so tokens never reach third-party code.

## 2026-12-16: round 2 selection and how third-party servers are run
- Measure: downloads in the last month (npm: api.npmjs.org over three npm searches;
  PyPI: pypistats.org over a hand-written list), reviewed in order, with a written
  decision per package in `audit/selection/review.toml`. The page refuses to build if
  an npm package above the cut has no decision.
- postgres-mcp (579K) was planned but cannot be installed: 0.3.0, its latest version,
  pins `pglast==7.2.0`, which PyPI no longer lists. The next package by downloads,
  mcp-server-motherduck, took its place, so CI needs no Postgres service.
- serena-agent is eligible but deferred to round 3 (T037) to keep round 2 at ten.
- Telemetry: switched off where the package documents how (env or config file);
  a package whose telemetry cannot be switched off is excluded. npm install scripts
  are off for every npm target (`npm_config_ignore_scripts`), because
  desktop-commander's postinstall sends an install event its telemetry setting does
  not cover.
- Python targets resolve dependencies as of their release date
  (`uvx --exclude-newer`): mcp-server-sqlite and chroma-mcp fail to start against
  today's `mcp` and `pydantic`.
- Each target gets its own HOME inside the throwaway back end; package caches stay
  shared so runs do not download everything again.
- Servers that write in the background (basic-memory) are read back through their
  own read tool, or with a probe wait; a tool error can count as state
  (`error_is_state`) when "not found" is the expected state before the first call.
- Selection code lives in `oncecall.selection` (not `scripts/`) so tests import it.

## 2026-12-16: how frameworks are tested (T032)
- A fault proxy (`oncecall.faults.http_proxy`) sits in front of the simulated payments
  service over Streamable HTTP. It lets the first `tools/call` reach the service and
  then delays the answer, drops the event stream, or answers 502. Faults at the HTTP
  layer work for every client without changing it. The same proxy is the base for
  T022 (late commit, duplicate delivery).
- The model is scripted: one tool call, then stop, whatever the tool returned. A
  second arrival is therefore the framework's or the client's doing. Model-level
  retries are what LIMBO and IdempotencyBench measure; not repeated here.
- Each framework runs in a throwaway environment (`uv run --isolated --no-project`,
  pinned packages, `--exclude-newer`), never in the project environment. OpenAI
  Agents SDK tracing is switched off (`set_tracing_disabled`, and the documented
  environment variable), so no request goes to OpenAI.
- The driver limit is 1,200 s, longer than every framework default seen (the
  LangChain MCP adapter reads a stream for up to 300 s), so the framework decides.
- The Claude Agent SDK is split into T032b: it runs the Claude Code CLI, which needs a
  model endpoint; a scripted model needs a local stand-in for the Messages API.

## 2026-12-16: the protocol is a generator of actions (M4)
Context: B7 asks for one protocol that runs in a simulator and against Postgres.
Decision: `oncecall.core.protocol.call` yields actions (claim, compare-and-swap,
send, read back, sleep, log) and receives their replies. The simulator interprets
them on a virtual clock and can stop a worker between any two actions; the runner
interprets them against a real store. The five seeded bugs are flags on the same
code, so the tests that catch them test the reference's code paths.
Alternatives: an async protocol with injected interfaces (crash points would need
cancellation at awaits, and determinism needs a custom event loop); a separate model
of the protocol for the simulator (two codes to keep in step).
Dependencies added: `hypothesis` 6.177.0 (MPL-2.0, dev only) for property tests that
shrink failing schedules; `psycopg[binary]` 3.3.10 (LGPL-3.0, optional extra
`postgres`, and dev) for the Postgres store. Postgres in CI is `postgres:18.7` with
trust auth (a throwaway service container, so no password exists).

## 2026-12-16: the proxy is built on the official SDK, not FastMCP (T050)
Context: T004 left the proxy library open, with FastMCP the leading option. FastMCP's
proxy page (gofastmcp.com/servers/proxy, read 2026-12-16) documents `create_proxy()`
with a fresh upstream session per request, tool lists cached for 300 s by default,
and no validation of upstream results. It does not document a way for middleware to
replace a tool result, nor retry or timeout behaviour. The proxy's core job is exactly
that: answer from the store without calling upstream, or refuse.
Decision: a low-level `mcp.server.Server` with our own `on_list_tools` and
`on_call_tool`, and one long-lived upstream `mcp.Client` owned by one task (anyio
needs a context manager entered and left in the same task). No second dependency.
Alternatives: FastMCP `create_proxy()` plus middleware (less code, but the part that
must not be wrong would rest on behaviour its docs do not describe); a fresh upstream
session per call (simpler, slower, no gain for correctness).

## 2026-12-16: proxy refusals are tool errors with a machine-readable status
A held, conflicting or not-approved call returns `isError: true` with text that says
what happened and what to do, and `_meta["oncecall/status"]` (and the operation key).
An agent reads the text; a program reads the status. A JSON-RPC error was rejected:
clients and frameworks often retry those, which is the very thing to avoid.

## 2026-12-16: the library harness runs every call in its own process (T053)
A kill after the effect must be a real kill, and the libraries keep state in their own
stores, so calls run as child processes and the tool keeps ground truth in a file. The
reference runs on a store with 20 ms latency per operation: with a local SQLite file
the race window of a read-then-insert claim is microseconds and the seeded bug would
show only by luck. A remote database has that latency, so the condition is realistic.
Alternative rejected: threads in one process (no real kill; a library's in-process
lock could hide a race that two workers would hit).

## 2026-12-16: how round 4 uses each library (T054)
Each adapter follows the library's README for multi-process use (SQLite, Postgres or
Redis store; no in-memory store, which the READMEs themselves call per-process), once
with its defaults and once or twice with the settings its README offers. Where waiting
would take a day (a 24 h record TTL), the adapter moves the library's injected clock or
the record's Redis TTL instead, and says so. A call still blocked after 60 s is stopped
and recorded as "no answer". The store is made unreachable with a path under a regular
file (an absent directory was not enough: one library created it, running as root).
Postgres and Redis ran as throwaway local servers; nothing of the libraries is vendored.
Alternative rejected: one "safest" setting chosen by us for every library (it would
mix our judgement into their results).

## 2026-12-16: round 3 adds servers without re-running round 2 (T037)

Context: round 2 ran ten servers twice with identical results; running them again for
three new servers costs time and adds nothing. Decision: `oncecall audit --base round2
--target ...` runs only the named targets and keeps the other rows, each marked
`carried_from`, and docs/AUDIT.md names them. The CI audit still runs every target.
Case choices: Serena runs in its `ide` context (no file or shell tools; the dashboard
and log window off); its `replace_content` case replaces text with text that does not
contain the needle, the common edit. Qdrant's only probe is its own `qdrant-find`,
because the local database is locked by the server. Alternatives: re-running all
thirteen (slower, no new information); a separate round file per server (summary
counts would be split).

## 2026-12-16: how the replication runs (T060, T061)

Context: plan B8 asks for IdempotencyBench through framework adapters under four
conditions, pre-registered and capped. Decisions:

- The benchmark scores; this repository does not. Each episode starts the benchmark's
  own `serve-mcp` server (pinned to commit 8d1c19c, in a throwaway environment), and
  the result is the benchmark's own result file. Alternative rejected: importing its
  world into our runner (our code would then be part of the measurement).
- Adapters talk to a Messages-API endpoint. A dry run points them at a local scripted
  stub (three fixed policies drawn from the task's steps), a real run at the
  provider. So the same adapter code runs in both, and the dry run checks the whole
  pipeline for free. The stub's numbers are never reported as results.
- The `proxy` condition puts `oncecall proxy` in front of the benchmark's `idem_keys`
  world: keys from the arguments, and an error result treated as unknown
  (`error_means = "ambiguous"`), because the benchmark reports a commit-then-timeout
  as an error text. That setting is what a user would choose for a service that
  accepts keys; it is stated in the report. Alternative: `read_back` through
  `list_effects` (needs matching on free text; not done).
- One model at first (Claude Haiku 5.5): at today's prices the provider's next model
  costs 20 times as much, and the plan's budget is about 10 EUR a month. The owner
  picks the final option in H6 (docs/COSTS.md). No temperature is sent; current small
  models reject it, so there is one sample per task.
- The plain adapter is a hand-written loop, not the SDK's beta tool runner: it must
  log each turn and route calls over MCP, and it mirrors the benchmark's own loop.
- New code dependency: none in the package; the adapters' packages are pinned in
  `bench/bench.toml` and installed only in throwaway environments.

## 2026-12-16: the web API (T070)

- FastAPI 0.168.1 as the optional extra `web` (and in the dev group for tests): the
  plan names it; the package itself does not need it.
- The playground runs in process: the world's fault transport, a scripted agent that
  tries once more after a failure, and, with protection on, the `once` decorator (the
  same core as the proxy) on a simulated clock. No model, no network, no cost. It
  shows the limit honestly: a duplicated delivery without keys gives two effects.
- Runs and spending are stored in SQLite; the deployment may move them to Postgres
  (T074). The live model is off unless a deployment passes a runner; when on, a live
  run starts only if today's spending plus the most one run may cost stays within
  the daily cap, so the cap is never passed.
- Placement: the plan's layout puts adapters in `src/oncecall/adapters/`; the bench
  adapters live in `bench/adapters/` because each runs in its own throwaway
  environment with packages the library must not depend on.

## 2026-12-16 Web site: static export, data file built by Python
- Context: T071. The site must show only numbers computed from stored results (no
  fabricated numbers), and library names must stay private until H12 + 14 days.
- Decision: Next.js 16.5.2 with `output: "export"`; the site imports one JSON file,
  `web/data/site.json`, written by `oncecall site-data` from the result files with the
  existing summarising code; a test fails if the committed file differs from a fresh
  build. Libraries show as "library A–E" unless `--name-libraries` is passed; the API does the same for `/api/results/libraries` unless `ONCECALL_NAME_LIBRARIES=1`. The
  playground and trace pages are client components that call the API; the API allows
  the site's origin through CORS (`ONCECALL_API_ORIGINS`). The project was written by
  hand, not with create-next-app, and `npm install --ignore-scripts` is used, so no
  third-party setup scripts run in the repository. TypeScript is pinned to 6.0.3
  because 7.0 is the new native compiler and Next's checks were written for 6.
- Alternatives: computing numbers in TypeScript (two implementations to keep in step);
  server rendering (needs a Node host; the plan's hosting is static plus one API).

## 2026-12-16 Local runs and browser journeys
- Context: T072. The plan asks for Docker Compose and scripted tests of the five user
  journeys (B3). This container has the Docker client but no daemon, and starting one
  needs root.
- Decision: `compose.yaml` (API on python:3.12.16-slim with uv 0.11.32, running as
  `nobody`; site built on node:22.24.0-alpine and served by nginx:1.30.9-alpine) is
  exercised in CI (`compose-e2e`). Locally `make web-e2e` runs the same Playwright
  tests against `uvicorn` and a static file server. Journeys 1 and 2 are command-line
  journeys and stay shell tests (`make proxy-e2e`, `make proxy-observe-e2e`); 3 to 5
  run in the browser. The cost cap is tested in `tests/test_api.py`; the browser test
  checks that the live model is off by default. `@playwright/test` is pinned to
  1.66.0; `PW_CHROMIUM` points at a preinstalled browser where needed.
- Alternatives: Playwright's `webServer` option (hides the server setup from the
  compose run); testing journeys 1 and 2 in the browser (they are not web journeys).

## 2026-12-16 Harness: concurrent callers start on a handshake
- Context: CI run 49822603284 failed once: `test_each_seeded_bug_shows[non_atomic_claim]`
  saw one payment, because one of the two processes started after the fixed start time
  (1.5 s ahead) on a slow runner, so the calls no longer overlapped.
- Decision: each caller signals "ready" after loading its library, and the harness
  lets both go at once (`_release` in `harness/cases.py`). Stable in 8 of 8 parallel
  runs under load. The stored round-4 rows (`audit/results/libraries.json`) were made
  with the fixed start time; their concurrent verdicts stand as recorded, and a rerun
  uses the handshake.
- Alternatives: a longer fixed lead time (still a race on a slow machine); retrying the
  test (would hide a harness that misses bugs).

## 2026-12-17 Round frameworks2: no version difference, so no `oncecall compare` (T190)
- Context: T190's rule builds `oncecall compare` only if a framework shows a different
  number of service calls or payments between two versions under the same option and
  fault. The round was declared in `audit/frameworks/ROUND2.md` and committed before
  any run.
- Result: 136 cases over round 1's pins (run again as the control), the newest release
  and a release six months older. No pair differed, and the control matched round 1 in
  every case. So `oncecall compare` is not built. Two frameworks have no older set
  (reasons in ROUND2.md, "After the run"); the 2.x MCP client has none by rule.
- The added fault (an error raised after the tool returned, from `mcp-retry-repro`)
  repeated the payment under every node retry policy, in every LangGraph version run:
  the retry policy re-runs a node whose tool call had already succeeded.
- Alternatives: resolving each older set's companions as of its own release date (a
  different question: old lock files rather than one changed package); not chosen
  before the run, so not used now.

## 2026-12-17 Actions pinned by commit id, refreshed by hand (T194)
- Context: ten workflows and `action.yml` called eight outside actions by tag; tags can
  move (on 17 December `v7` of `actions/checkout` pointed to 7.0.1, not to 7.0.0), and
  `release.yml` holds the right to publish to PyPI.
- Decision: every outside action is called by the 40-character commit id of the newest
  release under the major version already in use, with the release in a comment on the
  same line (`# vX.Y.Z`); no major version changed. `tests/test_action_pins.py` fails on
  any other `uses:` line except a local path, in both trees.
- Updates: the owner chose no Dependabot (2026-12-17, in the working session), so
  `.github/dependabot.yml` was removed before any merge. The pins are refreshed by hand
  at each release: `python3 scripts/action_pins.py` lists each pin against the newest
  release under its major version, and `--write` rewrites those behind (a step in
  `docs/RELEASES.md`).
- Trade-off: Dependabot updates the commit id and the version comment when the comment is
  on the same line; it raises vulnerability alerts for actions only when they are
  referenced by a semantic version, not by a commit id (GitHub documentation source,
  read 2026-12-17). The pins trade those alerts for a fixed tree; a fix in an action
  arrives only when the pins are refreshed, so between releases a fixed action is not
  picked up on its own.
- Alternatives: tags (the default; can be moved by whoever controls the action's
  repository); GitHub's workflow dependency lockfile (`.github/workflows/actions.lock`,
  made by the `gh actions-lock` extension; pins transitive dependencies too). The
  lockfile needs a tool the plan does not name, so it is a proposal below, not built.

## 2026-12-17 Launch plan, third issue (revision 4 and addendum)
- Context: the planning session sent revision 4 and an addendum at 14:15 UTC; the owner
  confirmed it in the working session the same day (H31).
- Decision: recorded as the third issue at the end of `docs/LAUNCH_PLAN.md`. New tasks
  T189 to T194 (T193 only if the public name changes); changed text of T171, T186 and
  T181; owner items H9 (notes), H14 (second form), H23 and H25 rewritten, H30 new. Three
  rules for every session in `AGENTS.md`. New "later, only if": a `pytest-oncecall`
  package, an example repository with one failing and one fixed pull request, SARIF and
  JUnit XML output, an OpenSSF Scorecard run. New "not to build": a hosted "compare my
  lock files" service, and `oncecall compare` before round 2 says it is needed.
- Where new work goes: documents and private drafts on the branch of pull request 2;
  code and workflow files on a new branch from its head, as a third draft pull request.
- Launch gate (changed): both pull requests merged, the first public push (T102), the
  Space (T112, T116), T194, T171, T189, and T193 if the name changes. It does not wait
  for H18, T190, T191, T192, T186, T180 or T181.

## 2026-12-17 A weekly traffic record (T188)
- Context: the launch plan's 31 March measures include "weekly traffic recorded (H28)",
  and H28 names "a weekly job", but no task built it. GitHub keeps traffic for 14 days.
- Decision: task T188, added (not a change of an existing task): a weekly workflow in
  the private repository, with a fine-grained token (Administration: read; the
  workflow's own token cannot read traffic), committing a merged JSON file to the branch
  `traffic`. Counts only, as GitHub returns them. Not exported.
- Alternatives: workflow artifacts (expire, and need downloading by hand each time);
  committing to the public repository (adds noise there and publishes the record);
  a third-party analytics service (not in the plan, and it would need an account).

## 2026-12-17 Harness: the seeded non-atomic claim gets a wide window
- Context: CI run 49967058059 failed once more on `test_each_seeded_bug_shows[non_atomic_claim]`
  with the handshake in place: the second caller read after the first inserted. The bug
  reads, then inserts, and the store's 20 ms latency left only that much time for both
  reads to land first.
- Decision: for this seeded bug only, the reference's store answers a read 0.2 s late
  (`GapStore` in `harness/adapters.py`), so both reads land before either insert. The
  case is then decided by the bug, not by scheduling. 5 of 5 runs of
  `tests/test_harness.py` passed. Stored rows are unchanged; the concurrent row of
  `reference+non_atomic_claim` was already `repeats`.
- Alternatives: a longer latency for every store (slows every case); retrying the test
  (would hide a harness that misses bugs).

## 2026-12-16 Reruns only for failures before the model acted
- Context: the pre-registration allows one marked rerun of an infrastructure failure
  and forbids reruns that could select a better model outcome. `--retry-errors`
  first reran any failed episode, unmarked, and zero cost was no proof the model had
  not acted (an adapter that crashes mid-episode writes no usage).
- Decision: adapters write a `model_called` marker before the first model request; only
  failures without it are rerun, once, and the new row carries `rerun_after`, which the
  report lists.
- Alternatives: rerun by zero cost (unsafe, above); no reruns at all (a start-up
  failure of the benchmark server would then cost a data point for no reason).

## 2026-12-16 Which projects the 14-day rule covers

Context: plan rule 9 says findings about other projects are named in public only 14
days after the maintainers got them. The publication check needs a list.
Decision: `audit/disclosure.toml`. library A and library E are `reported` (drafts
exist; blocked until sent plus 14 days). chroma-mcp and the mcp python-sdk 1.x hang are
`known_upstream` (public issues exist). deduplex, agentrelay and mycelium-runtime are
`no_defect`: FINDINGS.md shows they behave as their READMEs say, so there is no finding
to disclose. The site keeps calling every library "library A" to "E" until H11 anyway.
The MCP server audit found no false hints (AUDIT.md), and the framework repeats came
from retry options the frameworks document, so neither has a finding to disclose.
Alternatives: block every library name until H11 + 14 days (safe, but it would hold
back three projects with nothing to report, with no date to wait for).

## 2026-12-16 Standalone adapters are ports, checked against the originals

- Context: the offer to IdempotencyBench needs adapters with no oncecall dependency.
  The adapters in `bench/adapters/` belong to the pre-registered run and should not
  change after it.
- Decision: copies in `bench/upstream/adapters/` with their own command line
  (`_common.py`); a test compares each port's episode loop with the original's (AST,
  minus the runner's marker file), so they cannot drift.
- Alternatives: make the run's adapters thin wrappers around the ports (changes code
  of a finished pre-registered run); keep one copy only in the benchmark (not possible
  before the maintainer agrees).

## 2026-12-16 Second round: Sonnet 5.5 on the plain adapter only

- Context: the owner asked for a second model. The first round used Haiku 5.5 with
  three adapters (0.52 USD).
- Decision: Claude Sonnet 5.5, the provider's mid-priced model, with the plain adapter
  only, on the same 32 tasks and settings, in its own settings file and run directory.
  The first round's files stay as they are.
- Why: at the measured token use, all three adapters would cost about 10.6 USD, above
  the 10 USD cap; the plain adapter is the benchmark's own loop, so the model is the
  only thing that changes against the first round's plain cells. Same tasks make a
  paired comparison possible.
- Alternatives: Opus 5.5 (about twice the cost); a model from another provider (needs
  a new key, an account and adapter work); adding the model to `bench/bench.toml`
  (would change the first round's settings file after its run).

## 2026-12-16 The demo runs on a Hugging Face Docker Space (T110)

- Context: the plan (B9) put the site on a static host and the API with Postgres on a
  small paid server (owner item H7). The owner has Hugging Face PRO and chose it
  (docs/HANDOVER.md).
- Decision: one Docker Space on the free "CPU basic" hardware runs one container
  (`docker/space.Dockerfile`): the API serves the built site from the same process, so
  the site calls the API on its own origin and needs no CORS. SQLite in `/tmp`.
- Consequences, stated on the site and in docs/OPERATIONS.md: the disk is not
  persistent, so a restart forgets stored runs (trace links stop working), the daily
  spending counter and the visit counts; the Space sleeps after 48 hours without
  visits and the next visit restarts it. The daily spending cap is therefore also held
  by the model provider's own limit (H18), not only by the counter. The results shown
  come from committed files, so a restart loses nothing of the record.
- Visitor address: used only for the per-minute limits, in memory. The Space proxy's
  header is not documented (read 2026-12-16); the image reads `x-forwarded-for` and
  falls back to the socket address, in which case all visitors share one limit (the
  safe direction). If the header can be set by the visitor, the per-minute limit can be
  dodged, but the daily cap still holds because it counts all visitors together.
- Alternatives: Gradio Space (would mean rewriting the site; ZeroGPU is not needed);
  a paid server (cost, and an account the owner would have to run).

## 2026-12-16 Practice servers on the demo, not a hosted checker (T122)

- Context: visitors should be able to try `oncecall check` and their own agents
  against something real-looking, without installing the simulator. The plan forbids
  a hosted "check my server" service (it would call write tools on other hosts).
- Decision: the demo serves the simulated services itself, at
  `/practice/{sandbox}/{service}/{mode}/mcp`, one world per sandbox, through the MCP
  SDK's Streamable HTTP session manager in stateless JSON mode (one transport per
  request, so no session table to clean up). Sandboxes are made only by
  `POST /api/practice` and live in memory: 30 minutes idle, 200 at once, 500
  requests each, per-minute limits per client. Nothing is stored.
- DNS-rebinding protection is off for these endpoints: they are public by design,
  hold no secrets, need no credentials and every effect is simulated, so a page
  reaching them from another origin gains nothing.
- Alternatives: stateful sessions (a session table per world and its own expiry);
  letting any id create a sandbox (no way to hold the 200 limit).

## 2026-12-17 Open models through the Hugging Face router (T140, T143)

- Decision: the playground's live model and the open-model round call the router's
  OpenAI-compatible endpoint with a pinned `model:provider` id, so the price in
  docs/COSTS.md is the price paid. Models with mandatory reasoning were left out (their
  hidden reasoning tokens make the cost of a run hard to bound).
- The round reuses round 1's `openai-agents` adapter byte for byte. It reads its key
  from `ANTHROPIC_API_KEY`; the runner passes each model's own key under that name
  (`runner.model_env`), so the Hugging Face token reaches only the router and the
  Anthropic key is never sent there. Episodes are labelled by a short model name
  without "/" (episode ids are directory names).
- Live mode stays off until H18: the documentation does not say what a request does
  when the included credits run out.
- Alternatives: the Anthropic models for live mode (no free credits; the owner chose
  the included Hugging Face credits); a new adapter for the round (would break the
  comparison with round 1).

## 2026-12-17 Rephrased repeats: no embedding model, no synthetic pairs (T151)

- Context: the handover planned an embedding-similarity method for retries a model
  rewords. Building the labelled pairs showed that all 255 retries in round 1 repeated
  their arguments exactly (docs/REPHRASE.md).
- Decision: evaluate only the three dependency-free methods; no embedding model and
  no synthetic rewordings. The plan states in advance that nothing can meet the
  shipping rule on this data.
- Why: an embedding model could be measured only on false holds here, which does not
  justify a dependency and a download; synthetic rewordings would test a method
  against rules written by its author.
- Revisit: if a later round (the open-model round, T144) shows reworded retries, the
  same pair builder and rule apply to it.

## 2026-12-17 Launch plan approved (docs/LAUNCH_PLAN.md)

- Context: the handover (docs/HANDOVER.md, M11 to M17) makes the project public and
  gives it a live demo. Before that is used by strangers, three gaps would hurt a public
  tool: `check` reports "pass" when it observed nothing, reports reveal command lines and
  addresses, and a clone made before the rename (H14) could push the private tree to the
  public repository. After them, a stranger still lacks an install from the package
  index, a demo in one command, a first config without writing one by hand, a
  one-command reproduction of the audit, a first page that loads while the Space sleeps,
  a guide for server authors and one prepared launch.
- Decision: the owner approved the launch plan on 2026-12-17. It is kept in
  `docs/LAUNCH_PLAN.md` (never exported) and becomes milestone M18 (T170 to T187) and
  owner items H7 (rewritten), H9, H14 (ordered steps) and H21 to H28. Order: T187, T182,
  T183 before the first public push; then T170, T184, T172, T173, T171, T185, T174 to
  T179; after the launch T186, and T180 and T181 only if their conditions hold.
- This repository's rules win over the plan; a conflict stops the task and is written
  down for the owner.

## 2026-12-17 Launch gate

- Decision: the public launch needs PR 1 merged, the first public push (T102), the Space
  (T112, T116), T170 to T179, T182 to T185 and T187. It does not wait for H18, T180, T181
  or T186; those become later releases.
- The launch window is 12 to 21 January 2027 on the owner's decision (H9). It moves by
  as many days as the first public push is later than 10 January. Libraries with
  findings are named only 14 days after the date in H12.

## 2026-12-17 Version ranges in the package, exact pins in the lock (T170)

- Context: an exact `mcp==2.3.0` makes `pip install oncecall` fail beside any other tool
  that needs a different `mcp` 2.x.
- Decision: `mcp>=2.1.0,<3`. The SDK follows semantic versioning and keeps breaking
  changes for a major (its `VERSIONING.md`, read in the 2.3.0 source distribution);
  2.0.0 and 2.0.1 fail (`Client` does not accept `StdioServerParameters`), 2.1.0 passes
  the whole test suite (tested 2026-12-17). Extras: `psycopg[binary]>=3.3.10,<4`,
  `fastapi>=0.168.1,<1`. `uv.lock` keeps exact versions; the Space installs from it
  (`uv sync --locked`). CI job `package` installs the wheel outside the checkout with
  `mcp` 2.1.0 and with the newest allowed release.
- What `reproduce` reads (`audit/targets`, the published round) goes into the wheel by
  the build (`force-include`), so the repository keeps one copy of each.

## 2026-12-17 Launch plan, second issue (docs/LAUNCH_PLAN.md)

- Context: the owner handed over a second issue of the plan at about 02:45 UTC, written
  against this branch at c6e24b0. It replaces `docs/LAUNCH_PLAN.md`; where it differs
  from the recorded text, the recorded text follows it (its rule 4).
- T174: an agent cannot supply people new to the project, and its own run is not such a
  trial. "Done when" now asks for a scripted run in a clean container that uses only the
  commands printed in the README, labelled as scripted; the two timed trials by people
  become the owner item H29. The condition of T181 refers to those two times.
- T187: the push target must be confirmed private by GitHub, whatever its name; an
  unreadable answer refuses the push. The branch accepted a remote named `oncecall-dev`
  without asking; it now asks for that one too. The issue the public guard opens no
  longer asks for a history rewrite (a forced push, which an agent may not do, and which
  does not reach copies already fetched). The response for the owner, in
  `docs/PUBLIC_COPY.md` and `docs/OPERATIONS.md`: make the public repository private at
  once, delete it and create it again from the export, treat the files as disclosed, and
  send the reports of H12 the same day if they are not sent yet.
- T185: the plan now names the `basePath` a project site needs; the branch already builds
  the export under `/oncecall/`. No change.

## 2026-12-20 On PyPI the package is `oncecall-mcp` (T171, H7)

- Context: PyPI's pending-publisher form refused the project name `oncecall` ("This
  project name isn't allowed"), although no project with that name or a look-alike
  exists (`/pypi/<name>/json` answered 404 for oncecall, once-call, once_call, once.call,
  0ncecall, oncecal1). The name is on PyPI's own blocklist; asking for it (PEP 541) takes
  weeks to months.
- Decision (the owner's choice, 2026-12-20): the distribution is `oncecall-mcp`. The import
  package, the command `oncecall`, the repositories, the site, the Space and the dataset
  keep their names. The wheel also installs the command `oncecall-mcp`, so
  `uvx oncecall-mcp demo` works without `--from`. `docs/LAUNCH_PLAN.md` says `oncecall`
  for the package; this entry is the difference.

## 2026-12-21 Milestones M21 to M26: correct proxy, clearer site, four live features

- Context: a review of 0.1.0 with servers that answer the way common MCP servers do found
  twelve defects (T203 to T206). The worst: with the default setting an error answer counts
  as proof that nothing happened, so a retry can repeat the effect.
- Decision: the fixes come first, as 0.1.1. `error_means` then defaults to `ambiguous`. An
  error proves nothing: the official TypeScript SDK (1.32.3) answers with an error after the
  tool ran when the output does not match its schema.
- The owner's choices (2026-12-21): four features for visitors, in this order: You are the
  agent, Test your own agent, Break the protocol, Check your own tools. The design stays and
  is improved (colours, dark mode, menu, shorter pages, charts). The site names its builder
  with one link to the GitHub profile. The most visible work comes before the launch.
- Exception to "menus only, no free text" (B9): "Check your own tools" has a text box for a
  tool list. The text goes to no model and to no other server, and it is not stored.
- Dependencies these milestones may add: `jsonschema` (already installed through `mcp`); for
  development only `@axe-core/playwright`, ESLint with its React and accessibility rules,
  `openapi-typescript` and `pytest-cov`.
- T203: `jsonschema` is now a direct dependency (it was already installed through `mcp`). The
  proxy checks a call's arguments against the tool's schema before it sends them. References
  to other addresses are never fetched.
- T203: a look-up object with an error field, or with `ok` or `success` false, is unclear. A
  bare number under any other name (`{"status": 404}`) is no count. Unclear costs a hold, a
  wrong guess costs a payment.
- T205: an approval is identified by the operation and the hash of its arguments. Requests
  that waited under 0.1.0 are asked again.
- T205: only a held record stores the tool and its identifying arguments, because only a
  person needs them. A record that was purged, or an approval older than the retention, is
  gone for good: the same call then counts as new and needs a new approval.
- T206: the checker's last read comes after the retry and a pause as long as the time between
  the two reads before it, at least 1.1 seconds. A wrong `repeats` accuses a server of a
  fault it does not have, so an answer that moves by itself gives no verdict.
- T205: `retention_days` is at least 1 and has no default. Deleting a record that an agent
  may still retry would allow a second effect, so the user chooses.

## Proposals
- Workflow dependency lockfile (T194 follow-up, for the owner): GitHub documents a
  lockfile at `.github/workflows/actions.lock`, generated by the `gh actions-lock`
  extension, that pins every action including transitive ones and makes commit ids in
  the workflow files "no longer necessary". It needs that extension, which the plan does
  not name (rule 9), so it is not built. If the owner wants it: install the extension,
  run it once, and decide whether the lockfile replaces the commit ids or sits beside
  them.
