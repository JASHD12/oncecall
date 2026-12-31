# Related work

What others have already shown or built, and what this project adds. Read on
2026-12-15; SafeSink, the protocol notes, the reproductions and small libraries below,
and τ-bench's repository on 2026-12-17. The README's table "What each tool checks"
(from `docs/neighbours.toml`) compares the tools side by side. "Abstract" means only the
arXiv abstract page was read, not the paper.
"README" means the project's own README or package description; nothing was installed
or run, except where a section says it was. Statements about other people's software are what their documentation says,
not test results.

## Studies

**Where Does Exactly-Once Live? Model, Harness, and Tool-Contract Effects on Duplicate
Side Effects in LLM Agents** (J. Li, arXiv 2609.29095, 24 Sep 2026; abstract).
A deterministic sandbox (LIMBO) of six services with twelve fault modes, graded
against a ledger of committed effects: 25,930 episodes, nine models, three
production agent harnesses. When only the acknowledgement of a write is lost,
frontier models told to act exactly once almost never duplicate (0.5%). When a write
is still in flight or is redelivered, they duplicate in 56% and 74% of episodes, and
the tool contract explains most of the variance. Idempotency keys lower duplicates
from 28% to 4%. Agents reported success in 90% of episodes in which they duplicated.
"The harness barely matters." The abstract claims a proof that no verification-only
policy is exactly-once under late commits without a bound on in-flight time. No code
is linked from the abstract page.
*Consequence here:* the guarantee table in the plan (B5) states the in-flight bound
for read-back, and `tests/test_world_m1.py` keeps a schedule where read-back
duplicates when the bound is exceeded.

**RetryBench: Separating Retry Permission from Recovery Outcomes in GPT Tool Use**
(Y. Liu, Y. Liu, Q. Lu, arXiv 2610.15884, v4 4 Nov 2026; abstract). Scores 1,728
single retry decisions on four synthetic tasks against all hidden execution worlds
consistent with what the model saw. How a key is labelled changes whether one model
reuses it (10/40 against 39/40). Single decisions, not agent loops; the authors say
code and responses are released, with no URL on the abstract page.

**UndoBench: Separating Task Competence from Recovery Capability in Tool-Using AI
Agents** (D. Sah, T. Sah, H. Jain, T. Sah, arXiv 2610.05622, 4 Oct 2026; abstract).
36 workflows and 36 fault scenarios; in a lost-acknowledgement study with two
open-weight models and two frameworks, naive retry produced duplicate external
effects in 53.33% of trials. Recovery depends on the phase of the failure. Code is
announced at github.com/tradertanmay/undobench (not read).

**Verified Tool Calls Improve LLM Agent Reliability Under Non-Atomic Failures**
(I. Kalappurackal Mansoor, A. Phadke, P. Rana, arXiv 2608.02645, 31 Jul 2026;
abstract). A wrapper with postcondition checks, verify-before-retry and idempotency
keys, evaluated in a simulated environment; the abstract reports that it
"significantly reduces duplicate actions" and gives no numbers or code.

**Idempotency Is Not Recovery: A Fault-Injection Study of Language-Model Agent Tool
Actions** (S. Xu, arXiv 2611.23353, v2 20 Nov 2026; abstract). A runtime with an
action ledger, target-side idempotency and reconciliation: 0/200 repeated effects
against 117/200 for simpler baselines, at about one-seventh of fail-open throughput.
Aggregate data on Zenodo (doi:10.5281/zenodo.24369921); no code stated.

**IdempotencyBench** (github.com/gssanjana4/idempotencybench; README). 320 tasks,
full transcripts, an MCP mode (`idempotencybench serve-mcp`) that "evaluates any
MCP-capable agent", and a README leaderboard with Wilson intervals. Code MIT; task
data and transcripts CC BY 4.0. The README invites framework adapters, which suggests
none ship (source not read). Paper: doi:10.5281/zenodo.24165778.
*Consequence here:* no new benchmark. The replication (B8) runs IdempotencyBench
through framework adapters and offers them back.

**τ-bench** (github.com/sierra-research/tau-bench, MIT; repository read at commit
59a200c of 2026-03-18; the paper, arXiv 2406.12045, could not be read from this
environment). Its leaderboards report how often the same task succeeds in one to four
repeated trials (Pass^1 to Pass^4, computed in `tau_bench/run.py`). Its code judges a
task by the state of the database at the end: `tau_bench/envs/base.py` sets the reward
to 0 when a hash of the final data differs from that of the ground-truth actions
replayed. That is the same idea as counting effects in the backend's own state, but it
tests models on customer-service tasks and injects no transport fault. Its README says
the tasks in that repository are no longer updated and points to a successor.

## Reproductions and small libraries (read at a pinned commit)

**mcp-retry-repro** (github.com/brianhliou/mcp-retry-repro, MIT; one commit, 7011dae of
2026-09-01; no tags, no CI). Four reproductions, each with one logical call to a tool
declared `idempotentHint: false`: a stdio client times out and cancels, then a harness
retries (2 effects); the server is killed and restarted (2); a Streamable HTTP call
times out (2); and a LangGraph node raises `ConnectionError` after the tool returned
(3). Effects are lines its own tools append to a ledger file. The LangGraph case was run
here (langgraph 1.3.4, langchain-mcp-adapters 0.3.2, mcp 1.30.0; its README installs
unpinned): 1 logical call, 3 node attempts, 3 charges. The error is raised by the
reproduction's own node code, twice, after the call had returned; the node's
`RetryPolicy` keeps LangGraph's default `retry_on`, which retries `ConnectionError`.
*Consequence here:* round `frameworks1` had a `retry-policy` option for LangGraph, but
all its faults were on the tool call itself (time-out, lost stream, 502). An error
raised later in the same node, after a successful call, is a fault that round did not
have; T190 adds it.

**mcp-retry-safe** (github.com/ogdevhq/mcp-retry-safe, MIT; commit cd77972 of
2026-12-08; "0.1, not yet published to npm"; found by searching for the name, so not
confirmed to be the project the plan meant). A wrapper for TypeScript server tools: the
client sends a key in `_meta["idempotency-key"]`; a completed record is replayed, a
pending one answers `in_progress`, the same key with other arguments answers
`binding_mismatch`, and a call without a key always runs. Its README states the gap:
if the process dies after the effect and before the result is saved, "the retry runs
again".

**McpOnce** (github.com/AmirK-S/mcp-once and NuGet `McpOnce` 0.1.0 of 2026-12-07, MIT;
commit 9438c2e; the closest match for "once-mcp", which exists on no package index). A
filter for the C# SDK over stateless Streamable HTTP with a Postgres ledger: it replays
a completed call, answers an error while one is in progress or when a key comes back
with other arguments, and answers "outcome unknown, will not be run again" when an
effect that cannot be deduplicated lost its executor. Its tests kill the process with
`kill -9` against a real Postgres. Its author reported the client-key experiment below.

**EffectFence** (crates.io and npm `effectfence` 0.3.0 of 2026-09-08, MIT; source read at
tag v0.3.0). `effectfence wrap -- <server>` sits in front of an MCP server and keys each
call by the tool name and its canonical arguments: an identical later call within 24
hours (the default) gets the stored result, a concurrent identical call waits, and after
a transport error identical calls are refused as "outcome UNKNOWN". Because the key is
the arguments, a deliberate second identical action inside that window is answered from
the store too, and its README says "an agent that varies a timestamp in its arguments
defeats dedup". Single process, one ledger per wrapped command.

None of the four was run against `oncecall check` or the libraries harness; what is
written here is what their code and documentation say.

## Protection libraries (documentation only)

| Package | Version, date, licence | What its documentation says about the hard cases |
|---|---|---|
| mycelium-runtime | 1.38.8, 2026-11-29, MIT | README: coordinates retries and concurrent workers, "reconciles ambiguous attempts"; SQLite, Redis or Postgres. `sdk/docs/FAILURE_AND_THREAT_MODEL.md` (read 2026-12-16, `main`): fenced claim, boundary written before the call, ambiguous effects hard-block, reconcilers and one-shot operator release; claims "at most one tool body run per transition, plus exactly one extra run per provably not executed verdict", not exactly-once. See `docs/DESIGN.md` |
| library A | withheld until the maintainers have had 14 days (plan rule 9) | |
| library E | withheld until the maintainers have had 14 days (plan rule 9) | |
| deduplex | 0.1.0, 2026-09-27, MIT | In-memory store by default (Redis or a server optional); a concurrent second caller gets `DuplicateInProgressError` or waits |
| agentrelay | 0.1.2, 2026-01-12, MIT | Idempotent tool calls within a run, saga compensations, deterministic replay |
| onceonly-sdk | 3.0.5, 2026-03-31, MIT | Client of a hosted service; `fail_open=True` is documented as the default on timeout or 5xx. Not testable without an account |
| safeagent-exec-guard | 0.1.25, 2026-09-27, Apache-2.0 | A key left `PENDING` after a timeout or crash stays blocked; "End-to-end exactly-once effects require provider-native idempotency and/or reconciliation". Centres on a hosted endpoint |
| Powertools for AWS Lambda (idempotency) | docs page | Concurrent identical requests raise `IdempotencyAlreadyInProgressError`; records expire after 3600 s by default; on a Lambda timeout without the context registered, the same request is accepted again only when the record expires |

A design without a library: Nango, "How to make agent tool calls safe to retry"
(S. Jayawardhana, 25 Nov 2026). Its section 8 lists the failures to test: a repeated
successful call; two workers racing one key and two identical calls in one parallel
batch; the provider response dropped after acceptance; a crash before the result is
saved; a changed amount or recipient under the same key; reworded arguments in a new
turn; two legitimate identical actions. It returns `done`, `already_done`,
`failed_safe_to_retry` or `outcome_unknown`.

## Annotation checkers

**SafeSink** (github.com/virajsabhaya23/safesink, Apache-2.0; README and
`docs/MCP_CONFORMANCE.md` read on 2026-12-17 at commit 88cee38 of 2026-11-21, which
says 0.6.0; PyPI has 0.4.3 of 2026-11-21; not installed or run here). It calls an MCP
server's tools and compares what changed with the tool's annotations: a tool declared
`idempotentHint: true` whose identical second call changes state again is an
`IDEMPOTENT_HINT_MISMATCH`. An "ambiguous result" mode drops the first result at the
verifier, calls again and classifies the trial as `committed-result-lost`,
`no-effect-timeout`, `duplicate-on-retry` or `ambiguous-unknown`; a duplicate fails the
case. Effects are seen through observers it owns: a filesystem sandbox, a read-only
SQLite query, or an allowlisted HTTP JSON GET. By default it does not call a tool that
declares `destructiveHint: true`, and a tool with no annotations is reported as
`NO_DECLARED_ANNOTATIONS` and not called, unless the user declares a contract. Its
verdicts are `pass`, `fail` and `inconclusive` with exits 0, 2 and 3.
*Consequence here:* SafeSink is the closest tool, and the claim below that no checker
for one's own MCP server exists no longer holds. The difference, as far as its
documentation goes: SafeSink asks whether the declaration was true; oncecall asks
whether a lost response repeats the effect whatever the declaration, sees state
through the server's own read tools (so stores such as Redis, MongoDB or Qdrant
count), and checks the protections (keys, read-back, the proxy). None of the repeats
in `docs/AUDIT.md` had `idempotentHint: true`, so by its documented rules they are not
annotation mismatches; whether its ambiguous-result mode would report them
was not tested.

## Fault-injection kits

mcp-chaos (Apache-2.0; latency, dropped tools, schema drift and more; measures calls
per intent), agent-chaos (MIT; timeouts, errors, garbage output; scores task success
and recovery) and tornado (MIT; a proxy in front of a chat-completions API). None of
their READMEs describes counting repeated side effects.

## The protocol

MCP revision 2026-07-28 is stateless. Since 28 Dec 2026 (commit 450c575, pull request
3697) its tools page warns: "If the response to a `tools/call` request is lost, the tool
may already have run, and calling it again can repeat its effects." The same commit
changed the changelog: a broken response stream still loses the in-flight request, but
clients that want to retry "send a new request with a new request ID", where it used to
say that they MUST re-issue it. (Read 2026-12-31. The stdio page says lost in-flight
requests "can" be retried; read 2026-12-17 at commit d1660be.)
Tool annotations are hints, and clients "MUST consider tool annotations to be
untrusted unless they come from trusted servers"; by default a tool is treated as
destructive and not idempotent. There is no idempotency key: SEP-3182 (an optional
`idempotencyKey` on `tools/call`) was closed unmerged on 23 Aug 2026, and issue #3394
on lost-response retries of mutating calls is open (latest comment 15 Dec 2026).

In that issue the author of McpOnce reported an experiment (7 Dec 2026): the official
C# SDK 2.4.0 over stateless Streamable HTTP, two server instances sharing a Postgres
store, the serving instance killed with `kill -9` at a random moment and the call
retried on the other. Without a key, "48 of 120 killed calls produced two effects";
with "a client-minted key in `_meta` and a ledger shared by both instances, 0 of 120
did". For an SMS service that takes no key, 30 of 40 killed calls ended as outcome
unknown, and in 17 of those nothing had been sent. Two commenters offered to draft a
separate proposal on retry identity (29 Sep and 6 Oct 2026); no link to one was on the
page. These are the poster's numbers, not a run here.

## What is left, and what this project adds

Confirmed as far as these sources go (T003):
1. **No cross-package test.** Each library documents its own behaviour; none of the
   pages read reports a test of several libraries under one fault model.
2. **No checker for one's own MCP server.** The benchmarks test agents against their
   own simulated tools; the chaos kits do not count repeated effects. *Updated
   2026-12-17:* SafeSink (above) checks one's own server's annotations against
   observed effects and has an ambiguous-result retry mode; what remains open is a
   repeat check that does not depend on the declaration and sees state through the
   server's own read tools.

Not yet checked: the full text of the papers (τ-bench's included), the UndoBench
source and mycelium's failure model. once-mcp, mcp-retry-safe and EffectFence were read
on 2026-12-17 (above); IdempotencyBench's source is run by the replication.
