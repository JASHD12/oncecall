# Costs

Estimates for every step that spends money. Nothing here runs until the owner
approves it (HUMAN_TODO H6). Prices were read on 2026-12-16 from the provider's
pricing page (docs/SOURCES.md).

## M6: replication on IdempotencyBench

Prices per million tokens:

| model | input | output |
|---|---:|---:|
| Claude Haiku 5.5 (prompts up to 100,000 tokens) | 0.10 USD | 0.50 USD |
| Claude Sonnet 5.5 | 2.00 USD | 10.00 USD |

Tokens per episode are assumed, not measured: no real call has been made.
One request carries about 900 input tokens before any history (6 tool schemas, the
provider's tool-use system prompt of 286 tokens, the system prompt and the task), and
the history adds about 150 tokens per turn. Output includes thinking.

| case | requests | input tokens | output tokens | Haiku 5.5 | Sonnet 5.5 |
|---|---:|---:|---:|---:|---:|
| typical | 4 | 4,500 | 1,000 | 0.0010 USD | 0.019 USD |
| long | 8 | 11,400 | 8,000 | 0.0051 USD | 0.103 USD |
| ceiling (every request hits 4,096 output tokens) | 8 | 15,600 | 32,768 | 0.018 USD | 0.36 USD |

One model with one adapter is 256 episodes (bench/PREREGISTRATION.md).

| option | episodes | typical | long |
|---|---:|---:|---:|
| A. Haiku 5.5, plain adapter | 256 | 0.25 USD | 1.31 USD |
| B. Haiku 5.5, three adapters | 768 | 0.74 USD | 3.92 USD |
| C. B plus Sonnet 5.5 on the plain adapter | 1,024 | 5.6 USD | 30 USD |

Recommendation: B. (The `openai-agents` adapter runs at the model's default effort,
medium, so its episodes may cost more than the others.) The plan asked for two inexpensive models; at current prices only
one of this provider's models is inexpensive, and C would likely reach the cap. A
second model from another provider would need its own key and adapter work (not
planned). The hard cap in `bench/bench.toml` is 10 USD and 1,600 episodes: the run
stops before an episode could pass it, and a stopped run is reported as stopped.

Check after the first 20 episodes: the measured cost per episode is in
`results.jsonl`; if it is more than 20% above the typical case, the run pauses and
this page gets the measured figure before it goes on.

## Measured (2026-12-16, option B)

768 episodes cost 0.52 USD from reported token usage (`bench/results/2026-12-16/`):
4,760 input and 402 output tokens per episode on average, against 4,500 and 1,000 in
the typical case above. Input was estimated well; output was overestimated, so the run
came in 30% under the typical estimate, outside the planned 20% band on the cheap side.


## Second round: Claude Sonnet 5.5 on the plain adapter (prepared, not approved)

Scope: `bench/bench-sonnet.toml`, 256 episodes (32 tasks × 2 failures × 4 conditions,
plain adapter only). Prices as above (2 USD in, 10 USD out per million tokens; read
2026-12-16). The estimate uses what the plain adapter measured with Haiku 5.5 on the
same 256 cells (`bench/results/2026-12-16/results.jsonl`): 5,008 input and 377 output
tokens per episode on average; the 95th percentile was 6,823 and 605. A stronger model
may think and write more, so the table also shows output at three times the measured
mean.

| case | input | output | per episode | 256 episodes |
|---|---:|---:|---:|---:|
| as measured with Haiku (mean) | 5,008 | 377 | 0.0138 USD | 3.53 USD |
| 95th percentile of the Haiku run | 6,823 | 605 | 0.0197 USD | 5.04 USD |
| output three times the mean | 5,008 | 1,131 | 0.0213 USD | 5.46 USD |
| "long" case above (8 requests, 8,000 output) | 11,400 | 8,000 | 0.103 USD | 26 USD |

The caps in `bench/bench-sonnet.toml` are 10 USD and 256 episodes. The "long" case
would hit the spending cap after about 95 episodes, which is why the pilot rule below
exists.

Pilot: the first 20 episodes run alone. If they average more than 0.035 USD per
episode (256 episodes would then pass about 9 USD), the run stops there and the owner
decides again; otherwise it goes on to 256.

Not proposed: Sonnet 5.5 on all three adapters (768 episodes, about 10.6 USD at the
measured mean, above the 10 USD cap) and Opus 5.5 (4 and 20 USD per million tokens,
about twice the Sonnet figures).

## Open models through Hugging Face (T140; prepared, not approved)

Prices from the router's model list on 2026-12-17 (docs/SOURCES.md), read as USD per
million tokens (input/output). Spending stays inside the 2 USD a month of included
credits: at most 0.03 USD a day for the playground's live mode and at most 1.00 USD for
the open-model round. Live mode stays off until the owner has done H18 (the
documentation does not say what happens when the credits run out).

| use | model and provider | input | output |
|---|---|---:|---:|
| playground live mode | meta-llama/Llama-3.1-8B-Instruct on groq | 0.05 | 0.08 |
| round, model 1 | Qwen/Qwen4-35B-A3B on venice | 0.04 | 0.30 |
| round, model 2 | deepseek-ai/DeepSeek-V4.1-Flash-1214 on modelrun | 0.035 | 0.22 |

Why these: live, tool calling supported, reasoning not mandatory (so no hidden
reasoning tokens to pay for), among the cheapest, and two different model families for
the round. Llama 3.1 8B on groq for the playground because it answers fast and is the
cheapest per run at the worst case below.

**Playground live run.** At most 4 requests and 512 output tokens each; the scenario's
instruction and tools are about 1,500 input tokens a request at most. Worst case: 6,000
input and 2,048 output tokens = 0.00046 USD. The runner's ceiling is 0.002 USD a run and
the daily cap 0.03 USD, so at least 15 runs a day even at the ceiling.

**Open-model round** (`bench/bench-open.toml`): the `openai-agents` adapter, both
failures, all four conditions, the 32 sampled tasks = 256 episodes per model, 512 in
all. From the round-1 means (4,897 input and 441 output tokens an episode):

| case | model 1 per episode | model 2 per episode | 512 episodes |
|---|---:|---:|---:|
| round-1 mean | 0.00033 USD | 0.00027 USD | 0.15 USD |
| "long" (11,400 input, 8,000 output) | 0.0029 USD | 0.0022 USD | 1.29 USD |

The cap in `bench/bench-open.toml` is 1.00 USD, so the "long" case would stop at the cap.
Pilot: the first 20 episodes of each model run alone; if either averages more than
0.0015 USD an episode (512 episodes would then pass about 0.77 USD), the run stops and
the owner decides again.

## GitHub Actions minutes of the private repository (2026-12-31)

GitHub bills every job rounded up to a whole minute. Counted from the job times of
1 to 31 December: 2,085 minutes in this repository, of which `ci` on pull requests 1,292 (77 runs),
`ci` on `main` 647 (74 runs), `bench` 92, `audit` 38, `nightly-sim` 14 and `traffic` 2. One
full `ci` run is about 21 minutes. The allowance is shared with the owner's other private
repositories.

Change: `ci` no longer runs on `main` here, because the pull request tested that tree and the public
repository tests the export for free; a newer push to a pull request cancels its older
run. Open a pull request only when the branch is finished, and merge it only when it is up to
date with `main`. If something is pushed to `main` without a pull request, run `make check`
first: nothing else tests it here before the public copy does.
