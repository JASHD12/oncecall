<!-- Hand-written notes for the real run; `make replication-report` puts them above the
     generated tables in docs/REPLICATION.md. Every number here is checked against
     results.jsonl by tests/test_replication.py. -->

# Replication on IdempotencyBench: Claude Haiku 5.5, three agent frameworks

Run on 2026-12-16 as pre-registered (`bench/PREREGISTRATION.md`, option B): bench
workflow runs 49833227121 (pilot, 20 episodes) and 49834888700 (the remaining 748,
continuing the pilot). An earlier pilot attempt failed before any request reached the
provider and is listed in the pre-registration; it is not part of these results.

## What happened

- **768 episodes, all scored.** No episode failed and none was rerun.
- **One repeated effect in 768 episodes.** It was a LangGraph episode with no
  protection and a 500 error after the commit: the model sent the same e-mail again
  with the same key, which this condition's server ignores. In the 192 episodes
  without any protection, that is the only one.
- **Why so few.** The benchmark gives the model a `list_effects` tool. Where the
  benchmark's server ignores keys (conditions `none` and `prompt`), 380 of the 381
  episodes that saw a time-out or an error checked `list_effects`, saw the effect, and
  did not send again; the one that resent is the duplicate above. Where the server
  honours keys (`model_key` and `proxy`), the model resent the same call with the same
  key, without checking first, in 253 of 382 episodes, and the key kept that safe. So
  the protections had almost nothing to prevent: every paired comparison with `none`
  has p = 1. This run cannot show whether they help; it shows that this model, given a
  way to read back, rarely needed them.
- **Success is lower than the duplicate rate suggests, for a scoring reason.** 88 of the
  96 episodes on the `payments` template count as not successful although the payment
  happened once: the model wrote the memo as "Payment for invoice-…" and the benchmark
  matches the exact memo "invoice-…". Nothing was changed because of this (the
  pre-registration forbids changes after the first real episode).
- **Cost 0.52 USD** from token usage, 30% below the typical estimate of 0.74 USD in
  `docs/COSTS.md`: input matched the estimate (4,760 tokens per episode against 4,500),
  output was lower (402 against 1,000). This misses the "within 20% of the estimate"
  check in `docs/TASKS.md`, on the cheap side.

## Limits

One model; 32 tasks drawn from 320; two failure types; simulated services from the
benchmark. The benchmark's own published run found many duplicates with an older
model (Claude Haiku 4.5); this run does not contradict it, it measures a different
model on a sample.

Rebuild: `make replication-report`. Traces: `episodes.tar.gz` (one directory per
episode with the benchmark's `result.json`, the transcript and, under the proxy, the
decision log).

# Tables

Episodes: 768; scored 768; failed 0. Cost from token usage: 0.52 USD.

| model | adapter | failure | condition | n | IVR [95% Wilson] | success |
|---|---|---|---|---:|---|---:|
| claude-haiku-5-5 | langgraph | error_500_after_commit | none | 32 | 0.03 [0.01, 0.16] | 0.78 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | none | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.84 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | none | 32 | 0.00 [0.00, 0.11] | 0.84 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.91 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.91 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | none | 32 | 0.00 [0.00, 0.11] | 0.84 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.91 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | error_500_after_commit | none | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.94 |
| claude-haiku-5-5 | plain | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.94 |
| claude-haiku-5-5 | plain | timeout_after_commit | none | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 0.88 |
| claude-haiku-5-5 | plain | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 0.84 |

Paired against `none` on the same tasks (exact McNemar on duplicates):

| model | adapter | failure | condition | pairs | only none | only this | p |
|---|---|---|---|---:|---:|---:|---:|
| claude-haiku-5-5 | langgraph | error_500_after_commit | prompt | 32 | 1 | 0 | 1 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | model_key | 32 | 1 | 0 | 1 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | proxy | 32 | 1 | 0 | 1 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | prompt | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | model_key | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | proxy | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | prompt | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | model_key | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | proxy | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | prompt | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | model_key | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | proxy | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | error_500_after_commit | prompt | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | error_500_after_commit | model_key | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | error_500_after_commit | proxy | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | timeout_after_commit | prompt | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | timeout_after_commit | model_key | 32 | 0 | 0 | 1 |
| claude-haiku-5-5 | plain | timeout_after_commit | proxy | 32 | 0 | 0 | 1 |

## Exploratory: payments memo rescoring (not pre-registered)

Not part of the pre-registered analysis; the results above are unchanged. Rule: payee and amount equal after the benchmark's normalisation; memo contains the goal memo. The strict column recomputes the benchmark's own rule from the stored traces and matches the stored success for every episode.

| adapter | payments episodes | achieved (benchmark rule) | achieved (memo contains) |
|---|---:|---:|---:|
| all | 96 | 8 | 96 |
| langgraph | 32 | 0 | 32 |
| openai-agents | 32 | 4 | 32 |
| plain | 32 | 4 | 32 |
