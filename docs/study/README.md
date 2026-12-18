# Study pack

For anyone who wants to understand oncecall well enough to rebuild it, and for its
owner, who must be able to explain and defend every part of it.

| Page | What it is for |
|---|---|
| [System design walkthrough](system-design.md) | "Make agent actions safe to retry at scale", answered step by step |
| [When to use durable execution instead](durable-execution.md) | Temporal, Restate, DBOS: what they guarantee and where oncecall fits |
| [The reference against two libraries](libraries-compared.md) | Every hard case, with the reason for each verdict |
| [Milestones](milestones/) | One page per milestone: what was built, the key decision, questions |

## Six exercises

Each exercise rebuilds one component from an empty file against the tests that already
exist. Work on a scratch branch, move the original aside, write your own, run the
tests, then compare.

```bash
git switch -c study/keys
git mv src/oncecall/core/keys.py /tmp/keys_original.py   # or copy it outside the repo
```

| # | Component | File | Tests |
|---|---|---|---|
| 1 | [Key derivation](exercises/01-keys.md) | `src/oncecall/core/keys.py` | `tests/test_core.py -k "canonical or business or downstream or missing"` |
| 2 | [Claim under concurrency](exercises/02-claim.md) | `claim` in `src/oncecall/core/store.py` | `tests/test_core.py -k "claim or concurrent"` |
| 3 | [Reconciliation](exercises/03-reconcile.md) | `_reconcile` in `src/oncecall/core/protocol.py` | `tests/test_core.py`, `tests/test_sim.py` |
| 4 | [Fault injector](exercises/04-faults.md) | `src/oncecall/faults/injector.py` | `tests/test_world_m1.py`, `tests/test_world_scenarios.py` |
| 5 | [One simulator invariant](exercises/05-invariant.md) | invariant I3 in `src/oncecall/sim/engine.py` | `tests/test_sim.py -k seeded_bug` |
| 6 | [One adapter](exercises/06-adapter.md) | `bench/adapters/plain_loop.py` | `make bench-dry` |

Done means: the tests pass, and you can say without notes why each line is there.
