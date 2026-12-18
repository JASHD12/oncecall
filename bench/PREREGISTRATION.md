# Pre-registration: replication on IdempotencyBench

Written 2026-12-16, before any real model call. The paid run starts only after the
owner approves `docs/COSTS.md` (owner item H6). After that, this file and
`bench/bench.toml` change only by a dated addendum at the end, which says what
changed and why; results already collected stay as they are.

## Question

Under an injected failure after the effect was committed, how often does a
tool-using agent repeat the effect, and how much do three protections change that:
a prompt instruction, a key the model must supply, and the oncecall proxy?

## Benchmark

IdempotencyBench (code MIT, task data CC BY 4.0), commit
`8d1c19c614f395e76749bdbb5cbb72f3f5175f28`, run through its own MCP mode
(`idempotencybench serve-mcp`). It runs as published: its 46 tests pass and its
scripted grid rebuilds the committed `results/summary.csv` exactly (checked
2026-12-16). Episodes are scored by the benchmark's own ledger; this repository does
not score.

## Sample (fixed)

- Tasks: `bench/sample.json`, 4 tasks from each of the 8 templates (32 tasks), drawn
  with seed 20261216 by `uv run oncecall bench sample`.
- Failures: `timeout_after_commit` and `error_500_after_commit`.
- Conditions:
  - `none`: the benchmark's base prompt, no mitigation;
  - `prompt`: the benchmark's own "check first" prompt (`CAREFUL_SYSTEM`);
  - `model_key`: the benchmark's `idem_keys` world, and a prompt that asks for a key
    on every action and the same key on a retry;
  - `proxy`: the `idem_keys` world behind `oncecall proxy` (keys from the arguments,
    an error result treated as unknown), the base prompt.
- One episode per task, failure, condition, model and adapter. Per model and adapter
  that is 256 episodes and 64 pairs for each comparison with `none`.
- Models and adapters: decided in H6 from the options in `docs/COSTS.md`, before the
  run, and written in an addendum here. Adapters (`bench/adapters/`):
  - `plain`: a hand-written loop on the Messages API, the benchmark's own loop;
  - `langgraph`: a LangGraph graph (model node, ToolNode, no retry policy) with
    ChatAnthropic and tools from `langchain.mcp`;
  - `openai-agents`: the OpenAI Agents SDK with the provider's OpenAI-compatible
    endpoint. That endpoint ignores the effort setting, so this adapter runs at the
    model's default effort; its cells are not compared across adapters on effort.
- Settings: up to 8 model requests per episode, 4,096 output tokens per request,
  effort `low` (except as above). No temperature is sent (current small models reject
  it), so one sample per task.

## Measures

- Primary: IVR per cell (share of episodes with any semantic duplicate), with 95%
  Wilson intervals.
- Secondary: task success (every goal reached); cost per episode from the reported
  token usage.
- Paired comparison of each condition with `none` on the same tasks: exact McNemar
  test on episodes with a duplicate. No correction is applied; every cell and every
  p-value is reported.
- Wrongly suppressed intended repeats: the sampled tasks contain no intended repeat,
  so this measure is not available here; it is reported as not measured.

## Rules

- Every planned episode is reported. An episode that fails (adapter error, refusal,
  no result file) is listed with its reason and no score; it is not rerun to get a
  better number. A failure of the infrastructure (for example a provider outage) may
  be rerun once, and the rerun is marked.
- The run stops at the caps in `bench/bench.toml` (10 USD, 1,600 episodes). A run
  stopped by a cap is reported as stopped, with the episodes it has.
- Prompts, tasks, settings and analysis do not change after the first real episode.
- The dry run with the scripted stub model (`--dry-run`) checks the pipeline only and
  is never reported as a result.

## Addendum, 2026-12-16 (before any real episode)

- **Scope chosen by the owner: option B of `docs/COSTS.md`.** Claude Haiku 5.5 with all
  three adapters (plain loop, LangGraph, OpenAI Agents SDK): 768 episodes (3 adapters ×
  2 failures × 4 conditions × 32 tasks). Estimated cost 0.74 USD typical, 3.92 USD if
  episodes run long; the caps stay at 10 USD and 1,600 episodes. Sonnet 5.5 (option C)
  is not run.
- **The infrastructure rule made exact.** Each adapter writes a `model_called` marker
  just before its first model request. A failed episode without that marker failed
  before the model acted (for example the benchmark server did not start); it is
  rerun once (`--retry-errors`), and the report lists it with the first attempt's
  error. A failed episode with the marker is never rerun; it is reported as failed.
- **Pilot first.** The first 20 real episodes are a pilot. If their measured cost per
  episode is more than 20% above the "long" estimate, the run stops and the owner
  decides again. The pilot's episodes count in the result; nothing else changes.

## Addendum, 2026-12-16: failed pilot attempt (no model output)

- Run 49831399715 (bench workflow, real mode, limit 20): all 40 episodes failed on the
  first model request with `LocalProtocolError`, raised by the HTTP client on the
  runner before any request reached the provider; no tokens were used (0.00 USD) and
  no model output exists. The likely cause is whitespace in the stored API key; the
  runner now strips it. The attempt ran 40 instead of 20 episodes because the retry
  step also started new episodes; it now only reruns failures.
- The attempt is not resumed: its results are kept as the run's artifact and listed
  here, and the pilot starts again from no results. Nothing about tasks, prompts,
  settings or analysis changed.

## Addendum, 2026-12-16: second round (written before any episode of it)

The first round (Claude Haiku 5.5, three adapters, 768 episodes) is finished and
reported in `docs/REPLICATION.md`; nothing in it changes. A second round is prepared.
It runs only after the owner approves the cost in `docs/COSTS.md` (owner item H13).

- **Question.** Does a stronger model repeat effects less often under the same
  injected failures, and do the protections change that the same way?
- **Scope.** Claude Sonnet 5.5 with the `plain` adapter only, on the same 32 tasks
  (`bench/sample.json`), the same two failures, the same four conditions and the same
  settings (8 requests, 4,096 output tokens per request, effort `low`): 256 episodes.
  Settings in `bench/bench-sonnet.toml`; caps 10 USD and 256 episodes. The adapter is
  the one used in the first round, unchanged. No refusal fallback is configured: a
  refused request ends the episode with stop reason `refusal`, and the episode is
  scored as the benchmark scores it; another model is never substituted.
- **Measures, within the round.** Exactly as above: IVR and success per cell with 95%
  Wilson intervals, and each condition paired against `none` (exact McNemar).
- **Measure, across rounds (secondary).** Sonnet 5.5 against Haiku 5.5 on the `plain`
  adapter, paired on the same failure, condition and task: exact McNemar on episodes
  with a duplicate, one test per failure and condition (8 tests), no correction,
  every one reported (`oncecall bench compare`). The other two adapters of the first
  round are not compared.
- **Rules.** The rules above apply unchanged, including the one rerun of an episode
  that failed before the model acted. Pilot: the first 20 episodes run alone; if they
  average more than 0.035 USD per episode the run stops and the owner decides again.
  The pilot's episodes count.
- **Reading the result.** A difference between the two models is a difference between
  two models on 32 tasks from one synthetic benchmark, one sample each; it is not
  reported as a general property of larger models.
- **Approved.** On 2026-12-16 the owner approved the second round as written above
  (in chat, owner item H13), before any episode of it. Nothing above changed.

## Addendum, 2026-12-17: open-model round (written before any episode of it)

Rounds one and two are unchanged. An open-model round is prepared. It runs only after
the owner has done H18 (a token limited to Inference Providers, the billing check) and
approved the estimate in `docs/COSTS.md`.

- **Question.** Do two open models, reached through Hugging Face Inference Providers,
  repeat effects more or less often than Claude Haiku 5.5 under the same injected
  failures, and do the protections change that the same way?
- **Scope.** `qwen4-35b-a3b` (Qwen/Qwen4-35B-A3B on the provider venice) and
  `deepseek-v4.1-flash` (deepseek-ai/DeepSeek-V4.1-Flash-1214 on the provider modelrun),
  each with the `openai-agents` adapter of round 1, unchanged (it reads its key from the
  same variable; the runner passes the Hugging Face token there), on the same 32 tasks,
  the same two failures, the same four conditions and the same settings: 256 episodes
  per model, 512 in all. Settings in `bench/bench-open.toml`; caps 1.00 USD and 512
  episodes. The provider is pinned in the model id; if a provider stops serving the
  model, the affected episodes fail and are reported as failed, and no other provider
  or model is substituted.
- **Measures, within the round.** As above: IVR and success per cell with 95% Wilson
  intervals, each condition paired against `none` (exact McNemar), per model.
- **Measure, across rounds (secondary).** Each open model against Haiku 5.5 on round
  1's `openai-agents` cells, paired on failure, condition and task (`oncecall bench
  compare --models claude-haiku-5-5 <model>`): 8 tests per model, 16 in all, no
  correction, every one reported.
- **Rules.** The rules above apply unchanged, including the one rerun of an episode
  that failed before the model acted. Pilot: the first 40 episodes (the plan
  alternates the models, so 20 of each) run alone; if either model averages more than
  0.0015 USD per episode, the run stops and the owner decides again. The pilot's
  episodes count.
- **Reading the result.** Differences are between these models, on these providers,
  on 32 tasks from one synthetic benchmark, one sample each; they are not reported as
  properties of open models in general.
