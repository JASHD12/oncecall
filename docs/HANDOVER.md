# Handover plan: oncecall public, live on Hugging Face, with features for live users

Written 2026-12-16 for the agent that implements it, and approved by the owner the same
day. It covers this repository only. The tasks are in `docs/TASKS.md` (M11 to M17) and
the owner's items in `docs/HUMAN_TODO.md` (H14 to H20); this page says why and how.

## Context

The owner asked three things.

1. **Can the project be made public, and can people use it?** Not today, and not by an
   agent: changing visibility is the owner's action. `make publish-check` prints
   `NOT READY`: two libraries with unreported findings are named in 22 places and in
   the git history, and two owner parts are missing (the author in `CITATION.cff`, the
   README section "How this was built"). Nothing is deployed and the package is not on
   the package index, so nobody outside can use it yet.
2. **Improve it with the owner's Hugging Face PRO account.** PRO gives free hosting
   for a Docker Space, 2 USD of inference credits a month for open models, dataset
   hosting and custom domains. That removes the need for a paid server (owner item H7,
   hosting part).
3. **Features for live users**, so that a hiring manager for AI, ML, data science or
   software roles can try it live in two minutes, and so that engineers can really use it.

Owner's decisions (2026-12-16):
- **Public route: a clean copy now.** A new public repository from a cleaned snapshot
  with no history. The two libraries stay anonymous until 14 days after their reports
  are sent (H12).
- **Hugging Face spending: the included credits only** (at most 2 USD a month).
- **Features: all four groups** (live open-model mode, dataset and explorer, adoption
  tools, ML add-on), on top of the hosted demo.

Outcome: a public repository anyone can install from, a live demo on a Hugging Face
Space, a dataset on the Hub, and four feature groups, each with a measured result.

## State on 2026-12-16 (checked)

- `main` at 509825e, CI green, 454 tests pass. `AGENTS.md` and `docs/PLAN.md` (rules
  1 to 13) are the operating manual. Read them first.
- Works: `oncecall check`, the proxy and decorator, the simulator, the audit, the
  first test round (768 episodes), the web application (static Next.js export plus a
  FastAPI playground with a scripted agent), Compose, the wheel build.
- Open, all waiting for the owner: deploy (T074), package index (T085), public (T086),
  launch (T087), second round (T095; H13 steps 2 to 5).

## Rules added for this work (the existing rules stay)

1. **One gate for everything public.** Nothing reaches the public repository, the
   Space or the dataset except through the export (M11), and only when
   `scripts/publish_check.py` prints `READY` on the exported tree.
2. **The agent never sees a token.** The owner creates the repository, the Space, the
   dataset and the tokens. Secrets are named, never printed.
3. **Money.** Model calls through Hugging Face stay inside the included 2 USD a month:
   the playground's live mode at most 0.03 USD a day, the open-model round at most
   1.00 USD. An estimate goes into `docs/COSTS.md` and the owner approves it first.
4. **Pre-registration.** Every new measurement (open-model round, rephrase detector)
   gets its plan written before the first data point. Results are reported whatever
   they are.
5. **Not to be built:** a hosted "check my server" service (it would call write tools
   on other people's hosts), free-text prompts in the playground, a model leaderboard,
   anything that stores visitors' addresses.
6. Read the current official documentation before coding against Hugging Face, GitHub
   Actions or the MCP SDK, and record it in `docs/SOURCES.md` with the date.

## Hugging Face facts (official pages, read 2026-12-16; re-check before use)

| Fact | Source |
|---|---|
| PRO: 9 USD a month; 2 USD inference credits a month; custom domains; ZeroGPU 40 min a day | huggingface.co/pricing |
| Free Space hardware: 2 vCPU, 16 GB RAM, 50 GB disk that is not persistent; sleeps after 48 hours without visits; a visit restarts it; sleep time can't be changed on free hardware | docs/hub/spaces-gpus, spaces-overview |
| Docker Space: `sdk: docker`, `app_port` default 7860, runs as user id 1000, one public port, secrets and variables arrive as environment variables, outbound only on ports 80, 443, 8080 | docs/hub/spaces-sdks-docker |
| Inference Providers: OpenAI-compatible at `https://router.huggingface.co/v1`, tool calling with `tools`, provider prices without markup | docs/inference-providers |
| ZeroGPU works only with Gradio Spaces (not used here) | docs/hub/spaces-zerogpu |
| Space address: `https://<subdomain>.hf.space` | docs/hub/spaces-embed |

Not confirmed, the agent must check: whether a PRO account is billed beyond the
included credits without an action by the owner, and whether an individual can set a
spending limit; what client address header the Space proxy passes; how long a wake-up
takes; the "protected" Space visibility.

## Owner items (in `docs/HUMAN_TODO.md`)

- **H14 Public repository.** Rename the private repository to `oncecall-dev`, then
  create a new empty public repository `oncecall`. Start the agent's session with both.
- **H15 Owner parts** (already in H11): the author in `CITATION.cff`; the README
  section "How this was built".
- **H16 First public push.** Read the export report the agent sends and say OK.
- **H17 Hugging Face hosting.** Create a public Docker Space (free CPU hardware) and a
  dataset repository. Create a fine-grained token that can write only to those two.
  In the public GitHub repository add the secret `HF_TOKEN` and the variables
  `ONCECALL_SPACE_ID`, `ONCECALL_DATASET_ID`, `ONCECALL_API_URL`.
- **H18 Open models.** Create a token that can only call Inference Providers. Add it
  as the Space secret `ONCECALL_HF_TOKEN` and as an Actions secret of the same name in
  the private repository. Check on the billing page that nothing beyond the included
  credits can be charged. Approve the estimate in `docs/COSTS.md`.
- **Still open:** H12 (send the two reports, give the dates), H13 steps 2 to 5 (second
  round), H7 (package index account, optional for now).
- **Optional:** H19 a custom domain for the Space (PRO includes it; the domain itself
  costs money). H20 list the Action on the Marketplace; enable private vulnerability
  reporting; set the repository description and topics.

## Work, in order

The tasks are in `docs/TASKS.md` as M11 to M17, each with its "Done when". A task that
waits for an owner item is marked `[!]`; take the next ready task.

### M11. Public clean copy (first; everything public depends on it)

- **T100 Export.** `audit/export.toml` and `scripts/public_export.py` build the public
  tree from the tracked files into a directory outside the repository:
  - drop the files in `exclude` (the two libraries' adapters and reproductions under
    `audit/libraries/`, workflows that need private secrets such as `bench.yml`);
  - data through `oncecall.site.anonymize_libraries` (`audit/results/libraries.json`);
  - in text, replace every blocked spelling from `audit/disclosure.toml` with the
    letter from `oncecall.site.library_names`; drop whole lines that hold a link with a
    blocked name; export `disclosure.toml` without the blocked entries;
  - write `export-report.md` (never exported) with every dropped file and changed line.
  - Guard: `publish_check.run()` on the exported tree, lock files included; fail unless
    `READY`. Reuse `blocked_names`, `scan_text`, `scan_tree`.
  - Done when: a test with a planted name in a file, a path, a link and an archive
    member exports clean; CI job `public-export` exports and runs lint and tests inside
    the exported tree (tests of excluded files skip cleanly).
- **T101 Reading pass.** The agent reads every changed place and every mention of
  "library A" or "library B" for details that identify a project without its name
  (version numbers, quoted function names, issue titles, download counts). It
  generalises them through export rules, never in the private files. Done when: the
  report has a section "identifying details" and the owner has read it (H16).
- **T102 First push** (after H14, H15, H16): one commit in the public repository. Done
  when: public CI is green, its `publication` job prints `READY`, and
  `uvx --from git+https://github.com/<owner>/oncecall oncecall check ...` works in a
  fresh container (a variant of `scripts/clean_install.sh`).
- **T103 Routine in `AGENTS.md`.** The private repository is the working copy. After
  each task: export, guard, push. No hand edits in the public clone. A push that
  changes `export.toml` or `disclosure.toml` needs the owner's OK again. Issues and
  pull requests on the public repository: the agent reads and drafts, the owner posts.
  When H12's dates plus 14 days have passed, the export stops redacting on its own.

### M12. Hosted demo on a Hugging Face Space (replaces the server plan in T074)

- **T110 Decision and sources.** `docs/DECISIONS.md`: a Docker Space instead of a
  static host plus a server with Postgres; SQLite on a disk that is not persistent;
  run links and counters are lost on restart.
- **T111 One container.** `docker/space.Dockerfile` (Node build stage, Python stage,
  user id 1000, port 7860). `oncecall.api.app.create_app` gets `static_dir` and serves
  `web/out` after the API routes; the site calls the API on its own origin
  (`web/lib/data.ts`). `Limiter` takes the client address from the proxy header (check
  which one; keep it in memory only). Done when: API tests pass and the Playwright
  journeys (`web/e2e/journeys.spec.ts`) pass against the single container in CI.
- **T112 Deploy.** `scripts/space_bundle.py` and `deploy-space.yml` in the public
  repository (after CI passes on `main`, and by hand): build the bundle (Dockerfile,
  `src/`, `web/`, results, a Space `README.md` with `sdk: docker` and the notice),
  scan it with `scan_tree`, upload it to `ONCECALL_SPACE_ID` with `HF_TOKEN`. Needs H17.
- **T113 Guided demo.** Landing page: one sentence, four numbers, a button "Run the
  60-second demo". Playground presets in three steps (response lost with no
  protection: two payments; with oncecall: one; a service without keys: the call is
  held) and a side-by-side view. The trace page says links expire on restart. Done
  when: a new Playwright journey sees two effects, then one.
- **T114 Reviewer page `/review`.** Paths for 2, 10 and 30 minutes; sections for
  systems, AI and ML, data, and engineering practice, each linking to exact files; an
  architecture diagram from `docs/PLAN.md` B4. Numbers only from `web/data/site.json`
  (`oncecall site-data` adds test and CI job counts). No personal data.
- **T115 Operation.** `/api/stats` (runs per day by kind since start, no addresses);
  `uptime.yml` probes every six hours, which also keeps the Space awake, and stores
  probe and stats as artifacts; `docs/OPERATIONS.md` updated; a planned restart
  exercise with a written review, labelled as an exercise.
- **T116 Deployed journeys.** `space-e2e.yml` runs the journeys against the Space.
  Done when they pass; this closes T074 and unblocks T090.

### M13. Adoption tools

- **T120** `oncecall check --preset payments|orders|email` (built-in configs, from
  `docs/examples/check-payments.toml`), `--json`, and `--report FILE` (one
  self-contained Markdown or HTML file: table, effect counts, reproduction command,
  version, date, notice).
- **T121 GitHub Action.** `action.yml` (composite) at the repository root: inputs for
  the config, the server, strict mode and faults; it writes the table to the job
  summary and uploads the report. Done when: a CI job uses `./` against the simulated
  world, passes in `keys` mode and fails as expected in `lookup_only` mode with strict.
- **T122 Practice servers on the Space.**
  `/practice/{sandbox}/{service}/{mode}/mcp` over Streamable HTTP, built with
  `oncecall.world.mcp_server.build_server`. Each sandbox id (random, from a button on
  the site) has its own world. Limits: 30 minutes idle, 200 sandboxes, 500 calls each,
  a rate limit per client. The site shows the one command to copy. Done when:
  `oncecall check --url <practice address> --preset payments` gives the same table as
  the local world in every mode.

### M14. Dataset and results explorer

- **T130** `oncecall dataset build --out DIR`: JSONL per config (`audit`,
  `frameworks`, `libraries` anonymous while blocked, `replication_episodes`,
  `replication_turns` through `oncecall.bench.explore.episodes`) and a data card
  (licence CC BY 4.0 as in `oncecall.site.LICENCE`, columns, method, limits, credit to
  IdempotencyBench, citation, notice). Done when: counts equal `site-data` and
  `scan_tree` is clean.
- **T131** Upload step in the deploy workflow to `ONCECALL_DATASET_ID` (H17). Done
  when the Hub viewer shows every config and the README and site link to it.
- **T132 Explorer page `/explore`.** Filters for round, model, framework, failure,
  protection and task type. `site-data` precomputes every cell (count, rate, Wilson
  interval, success) into `web/data/cube.json`, so the browser only looks values up.
  Episode lists open the trace viewer from static files. Done when: cube totals equal
  the report tables and a Playwright journey passes.
- **T133** `make dataset-check` loads the published files and recomputes the README
  numbers (network; not part of `make check`).

### M15. Live open-model mode and an open-model round

- **T140 Sources and models.** Read the Inference Providers pages. Choose from the
  router's current list models that support tools: one cheap model for the playground,
  two for the round. Record id, provider, prices and date. If the account can be
  billed past the included credits with no limit, write that into H18 and keep live
  mode off until the owner accepts it in writing.
- **T141 Live runner.** `src/oncecall/api/live.py`, plugged into
  `create_app(live_runner=...)` (the caps, `Limiter` and `Store.add_spend` exist). Same
  world, fault and protection as `oncecall.api.playground.play`; the agent is the
  model with the scenario's tools, a fixed instruction, at most 4 requests and 512
  output tokens. Settings from the environment: `ONCECALL_HF_TOKEN`,
  `ONCECALL_LIVE_MODEL`, daily cap 0.03 USD, 0.002 USD per run; off without a token.
  Done when: tests with `oncecall.bench.stub.Stub` (it speaks Chat Completions) cover
  the cap, the ceiling, a time-out and a bad tool call, with no network.
- **T142** A "live model" switch on the playground with the model's name and the runs
  left today, and a tour step "watch a real model meet a time-out".
- **T143 Open-model round, prepared.** `bench/bench-open.toml` on the pattern of
  `bench/bench-sonnet.toml`: same 32 tasks and settings; the `openai-agents` adapter
  byte for byte as in round 1; per-model `base_url` and `key_env` in
  `oncecall.bench.runner`; cap 1.00 USD. An addendum in `bench/PREREGISTRATION.md`
  before any episode: each open model against Haiku 5.5 on round 1's `openai-agents`
  cells (`oncecall bench compare`), a 20-episode pilot with a stop rule. Estimate in
  `docs/COSTS.md` from the measured 4,897 input and 441 output tokens per episode.
  `bench.yml` gets the option. Done when a dry run passes.
- **T144 Run and report** (after H18). Failed episodes are reported, not rerun.

### M16. ML add-on: rephrased repeats

Round 1 showed that models reword free-text arguments (payments reached 8 of 96 goals
under exact matching and 96 of 96 when the memo only had to contain the goal text), so
a key built from the arguments can miss a reworded retry.

- **T150 Pair set.** From stored traces: pairs of effect calls to the same tool,
  labelled "same intended effect" or not from the benchmark's ground truth; intended
  repeats from the benchmark's task list if it has them; split by task type. Synthetic
  pairs only if labelled and reported apart.
- **T151 Plan first.** `docs/REPHRASE.md` before the test split is looked at: methods
  (exact arguments; normalised arguments; exact structured fields plus word overlap;
  exact structured fields plus cosine similarity from one pinned open embedding model
  from the Hub, on CPU), metrics (precision, recall, false holds, time per call), and
  the rule for shipping.
- **T152 Evaluation.** `make rephrase-eval` in a throwaway environment, started by
  hand in its own workflow; results in `audit/results/rephrase.json`.
- **T153 Integration, only of what the result supports.** A proxy option
  `similar = "ask"`: a call that looks like a reworded repeat is held for approval
  with the earlier call shown. It never drops a call on its own and is off by default.
  A playground scenario "the model rewords its retry". If no method meets the rule,
  report that and ship nothing.

### M17. Wrap-up

- **T160** Public README: install line, Space link, Action, dataset. A technology is
  named only if it runs (rule 10). `tests/test_readme.py` covers the new numbers.
- **T161** Study pages for M11 to M16 (`docs/study/milestones/`, `tests/test_study.py`),
  and the first monthly uptime and cost report (T090).
- **T162** Session summary in `docs/PROGRESS.md`: what is live, what waits for whom.

## Verification

- Every task: its "Done when", then `make check`, then green CI on the push.
- M11: `make publish-check` on the exported tree prints `READY`; the planted-name test
  passes; the public repository contains none of the blocked spellings
  (`gh api search/code` on the public repository after the push).
- M12: Playwright journeys pass locally, in CI and against the Space;
  `oncecall ops probe --url <Space address>` reports every call ok.
- M13: the Action's CI job; `oncecall check` against a practice address.
- M14: `make dataset-check`; the Hub viewer shows each config.
- M15: stub tests for every cap; the pilot's cost against the stop rule; spending
  shown on the Hugging Face billing page stays inside the included credits.
- M16: the evaluation reruns from stored pairs to the same numbers.

## How to start

1. Read `AGENTS.md`, `docs/PLAN.md` (rules 1 to 13), this page and `docs/PROGRESS.md`.
2. `git status`, `make check`, and the latest CI run. Fix anything red first.
3. Read `docs/HUMAN_TODO.md` and unblock what the owner has ticked.
4. Begin with T100. M11 comes first; M12 next; M13 to M16 can then go in any order
   (recommended: M13, M14, M15, M16); M17 last.
5. One commit per task (`T###: summary`), pushed to `main`, CI checked after each.
6. Ask the owner before anything that publishes, spends, or cannot be undone. A refused
   action is recorded in `docs/HUMAN_TODO.md` and not tried another way.
