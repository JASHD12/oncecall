# Rephrased repeats: plan (M16, exploratory)

Written on 2026-12-17, before any method below was run on the pairs. Not part of the
pre-registered replication (bench/PREREGISTRATION.md); every result from it is labelled
exploratory.

## Question

When an agent retries an effect, a protection that builds its key from the arguments
misses the retry if the model rewords a free-text argument. Does a similarity method
catch such retries without holding calls that are genuinely different?

## What is already known before any method runs

Building the pair set (T150) required labelling each pair from the benchmark's goals,
which shows the "same" pairs' arguments. On 2026-12-17, while building it:

- **All 255 "same" pairs have identical arguments.** In the 768 stored round-1
  episodes, every retry of an effect repeated the first call's arguments exactly. No
  model reworded a retry. (The memo finding in docs/REPLICATION.md is different: the
  model wrote "Payment for invoice-…" for the goal "invoice-…" in the *first* call
  already, and repeated that wording on retry.)
- No benchmark task has two intended effects on the same tool, so there are no hard
  "different" pairs inside one episode; all "different" pairs come from neighbouring
  tasks (source "next task").

So this data cannot measure what the question asks: there is no reworded retry to
catch. The plan below is kept so that the evaluation is fixed before it runs, and the
expected outcome is stated now: **no method can meet the shipping rule on this data,
and nothing ships.**

## Pairs (T150)

`oncecall rephrase pairs` writes `audit/results/rephrase-pairs.jsonl` from
`bench/results/2026-12-16/episodes.tar.gz` (`oncecall.bench.rephrase`): 895 pairs.
Whole task types go to one split by a fixed hash: dev = ambiguous, email (57 same,
139 different); test = calendar, files, multi_step, payments, read_then_act, tickets
(198 same, 501 different). Labels come only from the benchmark's goals.

## Methods

1. Exact arguments (what a key built from the arguments sees).
2. Normalised arguments (the benchmark's normalisation: case, spaces, quotes, numbers).
3. Structured fields equal after normalisation, and free text (`memo`, `title`,
   `subject`) sharing at least half its words (Jaccard >= 0.5).

Dropped before running: cosine similarity from an open embedding model. With no
reworded retries in the data it could only be measured on false holds, which does not
justify a new dependency and a model download (docs/DECISIONS.md). No synthetic
rewordings are made: a method would then be measured against rewording rules written
by the same person who wrote the method.

## Metrics, on the test split

- Recall on "same" pairs, and on "same" pairs whose arguments differ (none exist).
- False holds: "different" pairs a method calls the same, with a 95% Wilson interval.
- Precision.
- Time per pair is measured once and reported in the text, not stored (it varies by
  machine).

## Shipping rule

A method ships, as `similar = "ask"` (a matching call is held for a person, never
dropped; off by default), only if on the test split it:

1. catches at least one "same" pair that exact arguments miss;
2. holds at most 1% of "different" pairs, with the upper end of the 95% interval at
   most 5%; and
3. takes at most 1 ms per pair at the median.

If none does, the result is reported and nothing ships (T153).

## Result (2026-12-17; T152, exploratory)

`make rephrase-eval` (offline; no third-party code runs, so no throwaway environment
is needed) writes `audit/results/rephrase.json`; this table is generated from it
(`oncecall.bench.rephrase.report`):

| method | split | same caught | reworded caught | false holds [95%] | precision |
|---|---|---:|---:|---|---:|
| exact arguments | dev | 57 of 57 | 0 of 0 | 0 of 139 [0.000, 0.027] | 1.0 |
| exact arguments | test | 198 of 198 | 0 of 0 | 0 of 501 [0.000, 0.008] | 1.0 |
| normalised arguments | dev | 57 of 57 | 0 of 0 | 0 of 139 [0.000, 0.027] | 1.0 |
| normalised arguments | test | 198 of 198 | 0 of 0 | 0 of 501 [0.000, 0.008] | 1.0 |
| fields + word overlap >= 0.5 | dev | 57 of 57 | 0 of 0 | 47 of 139 [0.265, 0.420] | 0.5481 |
| fields + word overlap >= 0.5 | test | 198 of 198 | 0 of 0 | 24 of 501 [0.032, 0.070] | 0.8919 |

Time per pair on the development machine, median of five passes (not stored):
- exact arguments: 0.0001 ms per pair (median); meets the shipping rule: False
- normalised arguments: 0.0049 ms per pair (median); meets the shipping rule: False
- fields + word overlap >= 0.5: 0.0061 ms per pair (median); meets the shipping rule: False

**No method meets the shipping rule, as stated above before the run.** Every method
catches all 255 retries, because every retry repeated its arguments exactly, so none
can catch one that exact arguments miss (rule 1). Word overlap would also hold 24 of
the 501 different calls on the test split (4.8%, interval up to 7.0%) and 47 of 139 on
the development split: neighbouring tasks often share a payee, queue or calendar and
most of a title's words. It fails rule 2 as well.

## What ships (T153)

Nothing. No `similar` option is added to the proxy and no playground scenario is
added. What the data supports is narrower: in round 1, Claude Haiku 5.5 never reworded
a retry, so a key built from the arguments would have caught every one of them. Whether
other models reword (the open-model round, T144) is open; the pair builder and this
rule apply to that round unchanged.
