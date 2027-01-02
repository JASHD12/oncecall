# Progress

**Phase:** launch plan (`docs/LAUNCH_PLAN.md`, third issue of 2026-12-17, M18). The public copy is live at `JASHD12/oncecall` (T102); this private repository is `JASHD12/oncecall-dev`. **In progress:** T217 (ready for the launch): publish M22 and M23, run the live checks, freeze on 8 January. M21 is published; releases 0.1.1 (T208) and 0.1.2 are on PyPI. Older open tasks wait for the owner (H9, H12, H13, H18 and the other open H items) or for the launch (T186, T191, T192; T180 and T181 only if their conditions hold).

## Done log

- 2027-01-02 Version 0.1.2 brought into this repository. It was fixed, merged and released in
  the public copy on 2027-01-01 (public pull requests 4 and 5, run 53061623515), so the next
  export would have undone it. Public issue 3 checked with an own script: without `store` a
  retry after a restart acts twice; a wanted second call with the same arguments gets the
  first answer. The README says both now, and a test covers the second. `AGENTS.md` has the
  rule on Actions minutes.
- 2026-12-31 Release 0.1.1: `oncecall-mcp` 0.1.1 on PyPI and a GitHub release (run
  52875900065). `uvx oncecall-mcp@0.1.1 demo` ran from PyPI with an empty cache. The Action
  example, the example workflow and `CITATION.cff` name 0.1.1. T208 is done.
- 2026-12-31 T217, part 2. The MCP specification changed on 2026-12-28 (commit 450c575): it now
  warns that a repeated `tools/call` can repeat its effects, and it no longer says that clients
  MUST re-issue a lost request. The guide page, the field guide, `docs/RELATED_WORK.md`, the ten
  server notes and the launch drafts follow it; the draft issue for the conformance suite is
  withdrawn. The launch FAQ answers four more questions (MCP Rig, one duplicate in 768
  episodes, the memo rule, the defect in 0.1.0).
- 2026-12-31 T208, part 2. Before release 0.1.1: the README and the example workflow no longer
  say that the package is missing from PyPI; the first command explains why `repeats` still
  ends in `pass`, and what `--strict` changes (both run: exit 0 and 1). MCP Rig has a row in
  "What each tool checks". All action pins are current. The Action example moves to `v0.1.1`
  after the release, because the tag does not exist yet.
- 2026-12-22 T217, part 1. M22 and M23 are public (830ad93; ci, pages and deploy-space green).
  `space-e2e` failed on the Space: its host answered 429 to a burst from one address. The
  accessibility and layout tests now load each page once in one browser, and the workflow
  splits the Space run over two machines: about 1,450 requests each, where the whole suite
  made about 3,900 (counted on a local server). The phone menu test waits for the new page.
- 2026-12-21 T215, T216. "You are the agent": six rounds after the same time-out, every path
  played against the simulated services (`src/oncecall/decide.py`) and stored, so the page
  `/decide/` works offline. The first round stands on the home page, whose main button leads
  there. Keyboard and screen reader: each answer takes the focus, the result is announced.
  The launch drafts name the page.
  The trace inspector now tells a look-up that found nothing as a second send. Checked:
  `make check`, all browser tests (separate servers, one server, offline), a trial export
  (READY). The owner chose on 2026-12-21 to merge on these local
  checks, because the private Actions minutes are used up; the public repository's
  workflows test the update after the push.
- 2026-12-21 T213, T214. Engineering 5.1 and explore 3.6 phone screens; the practice command
  from PyPI; the logo in the preview image; `web/scripts/check-out.mjs` checks 277 internal
  links and the script size in CI. The server compresses, lets browsers keep hashed files,
  forgets quiet clients and stores only live-model runs. 200 visitors at once on a local
  server: no failed request in four runs.
- 2026-12-21 M21 published: pull request 21 (12 checks green), public 78888ba, all public
  workflows green (ci, pages, deploy-space, space-e2e). Release 0.1.1 waits for H34.
- 2026-12-21 T212. The results as drawings in HTML and CSS: squares per write tool with and
  without the proxy, dots per payment, a library grid, 95% intervals and delay bars. The
  tables stay, folded and sortable. On a phone 6.6 screens (it was 8.8; the aim of 5 would
  have meant leaving results out).
- 2026-12-21 The included Actions minutes of the private repository are used up until
  1 January. Merges into its `main` now carry `[skip ci]` when the tree is the one the pull
  request tested; pull requests wait for the owner's choice (see the report). The public
  repository has no such limit and tests every update.
- 2026-12-21 T209, T210, T211. Colours as tokens for light and dark with a theme button; axe
  finds no violation on any page at two widths in both themes (now part of the offline run).
  Menu of four entries with the current one marked, `/try/`, and a home page of 467 words
  and 5.5 phone screens (it was 7.9) with the builder's profile.
- 2026-12-21 T207. The 50 audited cases again with the proxy in front, plan first: none of
  the 15 repeating cases repeated, with the reply lost before the agent (second call
  answered from the store) or before the proxy (both calls held for a person).
- 2026-12-21 T208, prepared. Install lines use PyPI (`uvx oncecall-mcp`), 0.1.0 is in
  `docs/RELEASES.md`, the Action example names a version, T171, T085 and H7 are closed.
  Version 0.1.1 has written notes that say what 0.1.0 got wrong; the release waits for H34.
- 2026-12-21 T206. The checker reads once more after a pause; an answer that moves by
  itself gives `error`. The audit ran again with it: all 50 published rows confirmed.
- 2026-12-21 T205. `pending` lists held calls with tool, business key and reason; the
  refusal prints the whole command; approvals live in the store (Postgres too) and cover
  the exact arguments; `retention_days`; stores made by 0.1.0 get the new column on opening.
  Three further defects found on the way (15 to 17 in `docs/BUGS_FOUND.md`). `make proxy-e2e`
  now holds, lists, releases and approves with SQLite and, in CI, Postgres.
- 2026-12-21 T204. The proxy passes on resources, prompts, completions, instructions and
  all pages, survives a restart of the server, and takes keys by variable name.
- 2026-12-21 T203. An error answer proves nothing unless `rejected_text` names it; a
  look-up can be unclear. Simulated: no violation in 5,000 seeds per service mode.
- 2026-12-21 Planned M21 to M26 at the owner's request (`docs/TASKS.md`,
  `docs/DECISIONS.md`): a review of 0.1.0 found twelve defects in the proxy, the decorator
  and the checker, reproduced in memory except one that was read in the code. The README
  names the known problems and the settings that avoid them. No product code changed.
- 2026-12-20 Release 0.1.0: `oncecall-mcp` on PyPI and a GitHub release (run 50678805154).
- 2026-12-20 The tag push was refused by the session's GitHub proxy (403); `release.yml`
  now tags and releases from Run workflow with "release" ticked, so the owner needs no
  terminal.
- 2026-12-20 Release rehearsal passed: `oncecall-mcp` 0.0.1 on TestPyPI, installed and
  run in a clean container (release run 50674901053). Version 0.1.0 prepared; the tag
  waits for the owner.
- 2026-12-20 PyPI refused the name `oncecall`; at the owner's choice the distribution is
  `oncecall-mcp` (command, import package and every address unchanged): `pyproject.toml`,
  `uv.lock`, `release.yml`, the wheel globs in the scripts, release notes and tests.
- 2026-12-20 T086 recorded as done by T102. No other task is ready: the rest wait for
  owner items (H7, H8, H9, H12, H13, H18, H24, H26, H29), for a month of probes
  (T090, from 2027-01-18) or for the launch (T191, T192, T186).
- 2026-12-18 T202. Release 44c4fc0 passed CI, deployed to Pages and the Space,
  and passed the Pages browser run. The Space returned the host page title after
  repeated navigations in the full suite. Isolated title and menu checks passed.
  The layout suite now requests each route once, verifies application content,
  and resizes for all seven widths. Results with this change include 35 online
  and 15 offline checks locally, plus all 12 layout checks against the Space.
  The same public destinations and owner items apply. No paid model calls.

- 2026-12-18 M20 (T201). The homepage compares two recorded retries before installation.
  The trace inspector preserves the agent, proxy and service views, with links to individual
  events and JSON downloads. The explorer now reaches all scored episodes. The results
  and engineering pages link the stored decisions, experiments and tests. The guide
  quotes paths containing spaces. The repository description, topics and site URL are set.
  Local validation passed (620 Python tests, two Postgres skips, 33 online browser checks
  and 13 offline checks). The live destinations remain https://jashd12.github.io/oncecall/
  and https://jash700-oncecall.hf.space/. No paid inference or hosting changes.
  The other H21 items and release approvals remain separate.

- 2026-12-18 M19 published: pull request 12 merged (cd2b8b1, CI 12 jobs green); public
  `JASHD12/oncecall` 13fd4c8 from an export that printed READY; public CI and `pages`
  (run 50295278313) success. Live check: `web/e2e/layout.spec.ts` 4 passed against
  https://jashd12.github.io/oncecall/; `og:image` resolves (200, image/png); the tour
  played live runs from the Space (2, 1, 1 payments; none recorded).
- 2026-12-18 M19 (T195 to T200), at the owner's request (a site that
  visitors would use): a landing page with an animated before/after from the recorded
  runs, results as bars, a framework matrix and a library grid, a demo that plays by
  itself, the other pages on shared components, a phone menu (the old header ran off a
  375 px screen), link previews (`web/public/og.png` from `web/scripts/og-image.mjs`),
  icon, robots, sitemap, 404. New site-data fields `audit.servers`, `labels`,
  `project.site`, tested against the results. `web/e2e/layout.spec.ts` in the online and
  offline runs. The owner chose: product landing page, project only (no author block),
  work here and exported.
- 2026-12-18 T131, T133 done: the owner ran `publish-dataset` (H32); the Hub viewer
  shows all five configs with the built row counts; `dataset-check` SAME against the
  Hub. README, `/results` and `/explore` link the dataset and the demo from
  `[project.urls]`.
- 2026-12-18 T112, T116, T074 done: public push 0d22d84 ran CI, deployed the Space by
  itself and then `space-e2e` (Space 8 passed, Pages 8 passed). T090 waits for a month
  of probes.
- 2026-12-18 H17 done by the owner; the Space `Jash700/oncecall` runs (deploy by hand,
  run 50286005884) and the site on Pages switched to live runs. T116:
  `space-e2e.yml`, journeys made relative to the site address; 8 passed against the
  Space alone and against Pages with the Space. T131: `publish-dataset.yml` (by hand,
  H32).
- 2026-12-18 H27 done by the owner; the site is live at https://jashd12.github.io/oncecall/
  (pages run 50281016644). Checked in Chromium: home, tour, playground, method and
  results load; the tour plays recorded runs while the Space (`Jash700/oncecall`,
  empty, H17) sleeps.
- 2026-12-18 T101, T102, T103 done; T193 not needed (public name is `oncecall`). Public
  `JASHD12/oncecall`: d8e5da1 (first copy), e03e743 (CI: export job only in the
  private repository); CI green, `publication` READY; install from the public git
  address ran `oncecall check` with `result: pass` in a fresh `python:3.12` container.
- 2026-12-18 H15 and H16 done by the owner's delegation in chat: author `JASHD12` in
  `CITATION.cff` and `pyproject.toml`, the README section "How this was built" from the
  offered draft; export READY with no owner part open.
- 2026-12-17 At the owner's request the agent merged
  pull requests 1, 2 and 3 into `main` in that order (910b4bd, 5270097, 019d635). H14
  done: private repository renamed `oncecall-dev`, public `JASHD12/oncecall` created
  (empty). This clone's `origin` was repointed; `check_remote.py` prints OK. The first
  public push (T102) waits for H15 (name, "How this was built") and H16 (export report).
- 2026-12-17 T190 (third pull request): round `frameworks2`, declared beforehand in
  `audit/frameworks/ROUND2.md`: 136 cases, no version changed calls or payments, the
  control equal to round 1; `oncecall compare` not built. The added after-return error
  repeated the payment under every LangGraph retry policy.
- 2026-12-17 Drafts in `launch/` and `outreach/` made fact sheets (third issue's rule):
  the owner writes every post and note; each ends with a line "How it was built" to keep
  or reword; no request for stars or votes. Numbers re-checked (`draft_numbers: OK`).
- 2026-12-17 T189: table "What each tool checks" (README, site method page, from
  `docs/neighbours.toml`, sources checked by `tests/test_readme.py`); mcp-retry-repro
  (LangGraph case run here: 3 charges for 1 call), mcp-retry-safe, McpOnce, EffectFence,
  the client-key experiment and τ-bench placed in `docs/RELATED_WORK.md`; the arXiv paper
  could not be read (host not reachable). The after-call node error is new to
  `frameworks1`, so T190 adds it.
- 2026-12-17 T194 (third pull request, JASHD12/oncecall#3): eight outside actions pinned
  to release commit ids, a test in both trees. The owner chose no Dependabot: the file
  was removed and `scripts/action_pins.py` refreshes the pins at each release.
- 2026-12-17 Third issue of the launch plan (revision 4 and addendum) confirmed by the
  owner and recorded: T189 to T194, T171, T186 and T181 changed, H9, H14, H23, H25, H30.
- 2026-12-17 Revision 4 of the launch plan received from the planning session, kept
  unrecorded in `docs/LAUNCH_PLAN_REV4_RECEIVED.md` until the owner confirms it (H31).
- 2026-12-17 T188: weekly traffic record (private workflow, branch `traffic`); waits for
  the H28 token.
- 2026-12-17 T179: launch kit (private) with checked numbers, SafeSink placed in
  related work, a 63-second tour video made by a Playwright journey, H9 in order.
- 2026-12-17 T178: upstream pack (private): ten server notes from the code at the
  audited versions, a specification comment, a conformance issue; numbers checked by
  `scripts/draft_numbers.py`.
- 2026-12-17 T177: contributed audit targets (second table, false hints held 14 days),
  issue forms, "add your server in one file", good-first-issue drafts kept private.
- 2026-12-17 T176: check badge from `--json`; the README's badge is the one CI's Action
  run produces.
- 2026-12-17 T175: field guide skeleton, 14 example servers checked as declared, page
  `/guide`; wording waits for H22.
- 2026-12-17 T174: README first screen. Scripted run, not a trial by a person (H29):
  the README's first commands as printed, in a fresh `python:3.12-slim` container (uv
  installed with pip first, the install source replaced by the wheel of this commit,
  through this environment's proxy), reached the result table in 6 s
  (`make readme-trial`).
- 2026-12-17 T187 (second issue): every push target must be confirmed private by GitHub;
  the guard's issue gives the owner's response steps.
- 2026-12-17 T171 (prepared, still blocked on H7): release workflow, version check,
  small sdist, `docs/RELEASES.md`; not run.
- 2026-12-17 T185: the tour and playground play recorded runs while the API sleeps;
  Pages workflow ready (waits for H27); offline and online journeys pass.
- 2026-12-17 T173: `oncecall reproduce`; filesystem and sqlite from the wheel equal
  the published rows.
- 2026-12-17 T172: `oncecall init`; drafts run unchanged on the practice servers; on
  the audit targets the probes are weak (2 of 22 tool probes named right, `docs/INIT.md`).
- 2026-12-17 T184: `oncecall demo`, offline, two payments then one; 6 s by `uvx` from
  the wheel with an empty cache. Closes T170's check.
- 2026-12-17 T170: the wheel installs anywhere (`mcp>=2.1.0,<3`); package data for
  `reproduce`; checkout-only commands say so.
- 2026-12-17 T183: reports hide credentials; JSON has `schema_version` and a schema.
- 2026-12-17 T182: `check` has four outcomes (pass 0, fail 1, error 2, inconclusive 3);
  a run that observed nothing no longer passes.
- 2026-12-17 T187: `scripts/check_remote.py` before every push; public job
  `private-tree-guard`; H14 steps in order.
- 2026-12-17 Launch plan approved by the owner and recorded (`docs/DECISIONS.md`); M18
  (T170 to T187) and owner items H7, H9, H14, H21 to H28 added.
- 2026-12-17 T153/T152: rephrase evaluation; every round-1 retry repeated its arguments
  exactly, no method met the rule, nothing shipped (`docs/REPHRASE.md`).
- 2026-12-17 T150/T151: 895 labelled call pairs; plan committed before any method ran.
- 2026-12-17 T143: open-model round prepared (`bench/bench-open.toml`, per-model
  provider and key, addendum, dry run of 8 episodes); nothing paid has run.
- 2026-12-17 T140-T142: open models and costs from the router's list; live runner with
  ceiling, request limit, worst-case time-outs and the daily cap; switch and tour step
  hidden while off; journey with the stub model in CI.
- 2026-12-17 T132/T133: `/explore` from a precomputed cube that matches the report
  table; `make dataset-check` (Hub run waits for H17).
- 2026-12-17 T130: `oncecall dataset build`, five configurations and a data card.
- 2026-12-17 T122: practice MCP servers on the demo; `oncecall check` against one
  gives the local world's result in all four modes.
- 2026-12-16 T120/T121: check presets, JSON and report; the GitHub Action with a CI job.
- 2026-12-16 T110-T115: one container for a Hugging Face Space (journeys pass in CI),
  guided demo, reviewer page, stats, restart exercise. Deploy waits for H17.
- 2026-12-16 T100/T103: public export with its report and CI job; READY except the
  owner's parts. First push waits for H14 to H16.
- 2026-12-16 Handover written and approved by the owner: `docs/HANDOVER.md`, tasks M11
  to M17 (T100 to T162), owner items H14 to H20. No feature code yet.
- 2026-12-16 H13 step 1: the owner approved the second round as written; the run waits
  for the variable `ONCECALL_BENCH_APPROVED` and the pilot (H13 steps 2 to 5).
- 2026-12-16 T094: second round prepared (Sonnet 5.5, plain adapter, 256 episodes,
  estimate 3.5 to 5.5 USD); waits for H13. Nothing paid was run.
- 2026-12-16 T093: standalone adapters in `bench/upstream/adapters/`; dry run 6 of 6 in
  fresh environments; episode loops tested identical to the run's.
- 2026-12-16 T092: exploratory memo rescoring; benchmark rule reproduced (8 of 96
  payments achieved); with "memo contains" 96 of 96. Pre-registered results unchanged.
- 2026-12-16 T091: `make publish-check` and CI job `publication`; SECURITY.md,
  CONTRIBUTING.md, CITATION.cff. No secrets, e-mails or local paths found (files, traces,
  history); blocked only by the two unreported libraries and two owner parts.
- 2026-12-16 H12 prep: both library reproductions rerun (still reproduce); adapter offer
  updated with the real-run result; owner is sending the drafts.
- 2026-12-16 H6 closed: the owner removed `ONCECALL_BENCH_APPROVED`; no real bench run
  can start until it is set again.
- 2026-12-16 T063: real replication, 768 episodes, one repeated effect; Haiku 5.5 read
  back before retrying. Cost 0.52 USD, 30% under the estimate (outside the 20% band).
- 2026-12-16 T063 pilot: bench run 49833227121, 20 real episodes, all scored, 0.0163 USD
  (0.0008 per episode against 0.0010 typical and 0.0051 long in `docs/COSTS.md`): the
  check in the pre-registration passes. An earlier attempt failed locally (API key
  header) at no cost; recorded in `bench/PREREGISTRATION.md`.
- 2026-12-16 T061/T062: full dry run, 768 episodes, three adapters, all scored (one
  transient start-up error passed on retry); `docs/REPLICATION-DRYRUN.md`.
- 2026-12-16 T064: adapter offer drafted for IdempotencyBench (owner sends);
  `bench run --adapter` and `--retry-errors`.
- 2026-12-16 T083: write-up draft, launch pack and demo script in the private
  repository's `launch/`.
- 2026-12-16 T084: question sets for each milestone in the private repository's
  `prep/`.
- 2026-12-16 T082: study pack in `docs/study/` (exercises, design walkthrough,
  alternatives, library comparison, one page per milestone).
- 2026-12-16 T081: README opens with one sentence and three generated result lines;
  a test checks every number in it.
- 2026-12-16 T080: wheel builds; a clean install outside the repository runs
  `oncecall check` on the world (local and CI job `package`).
- 2026-12-16 T072: Docker Compose; the five B3 journeys pass locally and in CI
  (compose stack). The API now withholds library names too.
- 2026-12-16 T073: `docs/OPERATIONS.md`, `oncecall ops` (probe, backup, restore), uptime
  workflow waiting for a deployment.
- 2026-12-16 T071: static Next.js site (results, playground, trace, method) rendering
  only `web/data/site.json`, which `oncecall site-data` builds from stored results.

## Open risks

- Related work was read at abstract and README level; full papers, mycelium's failure
  model and the IdempotencyBench source are read before the audit.

## Surprising

- 2026-12-18 The export directory holds an empty `.git`. Copying it with `cp -a <export>/. .`
  into the public clone overwrote that clone's `.git/config`: the remote and the
  repository's own author identity were gone (history and refs were intact; `git fsck`
  clean). Caught before the push: the remote and identity were restored and the unpushed
  commit's author reset. Copy the export without its `.git` (for example
  `rsync -a --exclude .git <export>/ .`).
- 2026-12-18 Moving this session to a new cloud environment (for the site's and the
  Space's hosts) reset the checkout's `origin` to the public `JASHD12/oncecall`. A
  following `git checkout -B ... origin/main` put the public tree in the working copy;
  `check_remote` then said OK, correctly, since that tree held no private file. Nothing
  was pushed. Read `git remote -v` after any environment change, before a fetch.
- With a retry option switched on (OpenAI Agents SDK `max_retry_attempts`, LangGraph
  `RetryPolicy`), the framework re-sends the payment and the model is told it
  succeeded; nothing tells it the first attempt also went through.
- LangGraph through langchain-mcp-adapters waits forever after a dropped stream, even
  with 2-second timeouts (T038).

- Round 2 (ten servers, MongoDB in CI): no declared hint was contradicted. The only
  write tool that claims idempotency, basic-memory's `bm_delete`, held.
- postgres-mcp, the second-most downloaded Python server in the pool, cannot be
  installed today (a pinned dependency version no longer on PyPI).
- chroma-mcp prints plain text on stdout (T036).

- Round 1 found no false hint in the official reference servers: the tools that
  repeat (`append_file`, `edit_file`) declare that they are not idempotent.
- 2026-12-15 the SDK client in `auto` mode seemed to fail over stdio; on 2026-12-16 it
  did not reproduce (T033). Targets keep `mode = "legacy"`, as the stored rounds used it.
- `@modelcontextprotocol/server-memory` 2.2.3 declares Node >= 24; it ran on Node 22
  with a warning. CI uses Node 24.

- The LIMBO abstract reports that lost acknowledgements are rarely duplicated by
  frontier models; in-flight and redelivered writes are the hard case. The checker
  should cover `late_commit` and `duplicate_delivery`, not only `lost_response`.

## Session summary (2026-12-16)

- Done this session: M3 round 3, M6 prepared with a full dry run, M7 (API, site,
  Compose, browser journeys, operations), M8 preparation (clean install, README with
  checked numbers, study pack), private drafts (write-up, launch pack, demo script,
  explain-back, adapter offer).
- Open, owner only: H7 (hosting and package index), H8 (rewrite of keys and claim), H9 (launch),
  H11 (public, after H12 + 14 days), H12 (send the maintainer drafts).
- Fixed on the way: a timing flake in the harness's concurrent case (handshake start).

## Session summary (2026-12-17)

- Done on the branch `claude/handover-m11-m17` (one pull request, not merged): M11
  export, M12 Space image and demo pages, M13 presets, report, Action and practice
  servers, M14 dataset and explorer, M15 live runner and open-model round prepared,
  M16 rephrase evaluation (negative), M17 README and study pages.
- Waiting for the owner: H14 to H16 (public repository and first push: T101, T102),
  H17 (Space and dataset: T112, T116, T131, T133, T161b), H18 (live mode and the
  open-model round: T144), H13 steps 2 to 5 (second round), H12 (reports), H7.
- The export rules gained a listed exception: the date term of one hidden project
  appears as calendar dates in `audit/results/rephrase-pairs.jsonl`; the report lists
  it for the owner's reading (H16).
- Nothing paid ran; no token was seen.

## Session report (2026-12-17, third issue of the launch plan)

- Live addresses: none. Nothing is deployed, published or posted; the repository is
  private (`scripts/check_remote.py` OK before every push).
- Pull requests (drafts, none merged): JASHD12/oncecall#1 (M11 to M17), JASHD12/oncecall#2
  (M18 documents and drafts; this branch), JASHD12/oncecall#3 (M18 code and workflows:
  T194, T190; branch `claude/m18-code-pins`, based on this branch).
- Commits this session: on this branch 72faa79 (third issue recorded), c3c1d3e (T189),
  6632e3b (drafts as fact sheets), and this report; on the third branch eb7e0bd (T194),
  e59a9dd (round 2 declared before any run), fa12753 (round 2 runner), 9b25cd1 (round 2
  published), aff43c9 (no Dependabot; pin refresh script).
- Checks: `make check` 605 passed, 2 skipped here and 612 passed, 2 skipped on the third
  branch; `draft_numbers: OK`; `make public-export` READY (owner parts open: 3) on both;
  the exported copy's tests for the table, the pins and round 2 pass; the site's journey
  3 with the new table passes in Chromium; CI green on every push checked
  (72faa79, c3c1d3e, 6632e3b, eb7e0bd, e59a9dd).
- Result files: `audit/results/frameworks2.json` (third branch); `docs/neighbours.toml`
  (table source); `docs/FRAMEWORKS.md` round 2 section.
- Known limits: τ-bench's paper and the posting rules of the launch venues could not be
  read (hosts not reachable); 83 hidden comments of specification issue 3394 not
  loaded; McpOnce and mcp-retry-safe found by search, not confirmed to be the projects
  the plan named; round 2 has one run per case and no older set for three frameworks.
- Running costs: none. No paid model call, no hosted service; the scripted model ran
  locally.
- Owner approvals still open: H7, H8, H9, H11 to H30 (see `docs/HUMAN_TODO.md`); the
  public name (T193); the proposal on GitHub's workflow lockfile
  (`docs/DECISIONS.md`, Proposals).

## Session report (2026-12-18, merge and first public copy)

- Live addresses: public repository https://github.com/JASHD12/oncecall (commits
  d8e5da1, e03e743, ae4751d); site https://jashd12.github.io/oncecall/ (H27, recorded
  runs while the Space sleeps); Space https://jash700-oncecall.hf.space (H17); dataset
  https://huggingface.co/datasets/Jash700/oncecall-runs (H32). PyPI waits for H7. No post, report or message was sent.
- Private `JASHD12/oncecall-dev`: pull requests 1, 2, 3 merged in order (910b4bd,
  5270097, 019d635); 4 (H14), 5 (H15, H16: 15919a9) and 6 (CI export job only in the
  private repository) merged, each with CI green; `scripts/check_remote.py` OK before
  every push of the private tree.
- Checks: `make check` 615 passed, 2 skipped; `make public-export` READY (owner parts
  open: 0); a scan of the exported tree found no excluded file, no H12 name, handle
  or address; public CI 11 jobs success, 1 skipped (pages and Space skipped for lack
  of variables).
- Known limits: the owner parts (H15) and the report reading (H16) were done by the
  owner's delegation in chat; replace the author name or the "How this was built"
  wording at any time and the next sync carries it. Public branch protection and
  private vulnerability reporting are not set (H20, H21).
- Running costs: none.
- Owner approvals still open: H7 (PyPI), H8, H9 (posts), H12 (sending the maintainer
  reports; names stay out of public text until its date), H13, H17 (Hugging Face),
  H18, H20 to H30 (repository settings, Pages, traffic token, trials, Zenodo, talks);
  the proposal on GitHub's workflow lockfile (`docs/DECISIONS.md`, Proposals).

## Session report (2026-12-18, M19 site redesign)

- Live addresses: https://jashd12.github.io/oncecall/ (new design, pages run
  50295278313); public commit 13fd4c8; the Space `Jash700/oncecall` answers the site.
- Private: pull request 12 (T195 to T200, merged as cd2b8b1), with a merge of `main`
  that kept T131's dataset links (dddae25).
- Checks: `make check` 619 passed, 2 skipped; browser runs online 12 passed, offline 7
  passed, live-mode journey passed; CI 12 jobs green; `make public-export` READY (owner
  parts open: 0); the layout gate passed against the live site.
- Known limits: the tour-video spec was not run here (Playwright's ffmpeg is missing in
  this environment); its assertions are those of the tour journey, which passed.
  `web/public/og.png` is made by `web/scripts/og-image.mjs` from `site.json` and must be
  remade when the headline numbers change.
- Running costs: none.
- Owner approvals still open: H33 (social preview of the public repository) and the
  earlier open items.
