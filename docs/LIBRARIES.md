# Protection libraries on five hard cases

Generated 2026-12-16 by `uv run oncecall libraries ... --out audit/results/libraries.json`
from the stored rows. Method: PLAN.md B4.3, code in `src/oncecall/harness/`.

Each library wraps the same simulated tool (pays an invoice; ground truth in a
file). Every call runs in its own process, so a kill is a real kill. A verdict
counts effects in the ground truth, never what a call returned:

- `safe`: at most one effect;
- `repeats`: two effects for one intended payment;
- `silent_replay`: same key, other arguments, and the caller was told it worked;
- `error`: the harness or the library crashed (not a verdict on safety).

Cases: `concurrent` (two callers, one key, same moment); `killed` (the process
dies after the effect, before the record; a new process retries); `store_down`
(the store is unreachable for one call, then a retry); `other_args` (one key,
other arguments); `expired` (a retry after the record has expired).

## The harness, proved on the reference and its five seeded bugs

The reference uses a store with 20 ms latency per operation, like a database
across a network. The correct reference is safe everywhere except `expired`
without keys, a limit DESIGN.md states. Each seeded bug must show somewhere.

```
library                           setting         concurrent     killed         store_down     other_args     expired        
reference                         neither         safe           safe           safe           safe           repeats
reference                         keys            safe           safe           safe           safe           safe
reference+no_write_ahead          neither         safe           repeats        safe           safe           repeats
reference+no_write_ahead          keys            safe           safe           safe           safe           safe
reference+blind_retry_on_takeover neither         safe           repeats        safe           safe           repeats
reference+blind_retry_on_takeover keys            safe           safe           safe           safe           safe
reference+non_atomic_claim        neither         repeats        safe           safe           safe           repeats
reference+non_atomic_claim        keys            safe           safe           safe           safe           safe
reference+fresh_key_after_timeout neither         safe           safe           safe           safe           repeats
reference+fresh_key_after_timeout keys            safe           repeats        safe           safe           safe
reference+fail_open               neither         safe           safe           repeats        safe           repeats
reference+fail_open               keys            safe           safe           safe           safe           safe
```

## Libraries

```
library                           setting         concurrent     killed         store_down     other_args     expired        
library A                         default         safe           repeats        safe           safe           repeats
library A                         safest          safe           repeats        safe           safe           safe
deduplex 0.1.0                    default         safe           safe           safe           repeats        repeats
deduplex 0.1.0                    business_wait   safe           safe           safe           silent_replay  repeats
agentrelay 0.1.2                  default         repeats        repeats        safe           repeats        repeats
mycelium-runtime 1.38.8           default         safe           safe           safe           safe           safe
mycelium-runtime 1.38.8           short_lease     safe           safe           safe           safe           safe
library E                         default         safe           safe           safe           repeats        safe
library E                         business_key    safe           safe           safe           silent_replay  safe
library E                         stale_60s       safe           safe           safe           repeats        safe
library E                         stale_1s        safe           repeats        safe           repeats        safe
```

Settings:

- library A, `default`: settings withheld (plan rule 9)
- library A, `safest`: settings withheld (plan rule 9)
- deduplex 0.1.0, `default`: RedisStore, key from all arguments (README example), on_race='raise'
- deduplex 0.1.0, `business_wait`: RedisStore, key from invoice_id, on_race='wait'
- agentrelay 0.1.2, `default`: Quickstart: one agent_session per call, SQLite file
- mycelium-runtime 1.38.8, `default`: SQLite ledger, non_idempotent_mutate, lease 3600 s
- mycelium-runtime 1.38.8, `short_lease`: as default, lease_ttl=2 s (take-over reached in the run)
- library E, `default`: settings withheld (plan rule 9)
- library E, `business_key`: settings withheld (plan rule 9)
- library E, `stale_60s`: settings withheld (plan rule 9)
- library E, `stale_1s`: settings withheld (plan rule 9)

What each call returned is in `audit/results/libraries.json`.

## What the rows mean (round 4, 2026-12-16)

Read with care: a `safe` verdict means at most one payment, not that the call ended
well. Several libraries stay safe in the `killed` case only by blocking every retry.

- **library A.** `killed` repeats in both settings: when the worker dies after the
  effect and before it records completion, its lease runs out and the next caller runs
  the function again. Everything else held. Details are withheld until the maintainers
  have had 14 days (plan rule 9).
- **library E.** By default a killed call is never taken over: every retry waits and
  fails, so the effect happens once but the caller gets no result. With a short
  take-over setting the handler runs again and `killed` repeats; with a business key a
  retry with another amount gets the first result (`silent_replay`). Details are
  withheld until the maintainers have had 14 days (plan rule 9).
- **deduplex 0.1.0.** A killed call leaves the key in progress for its TTL (24 h); every
  retry raises `DuplicateInProgressError` until then. After the TTL the key is free and
  the effect repeats (`expired`). The key is whatever the caller derives: from all
  arguments, another amount is a new action (`repeats`); from the invoice alone, another
  amount gets the first result (`silent_replay`). The README asks the caller to choose.
- **agentrelay 0.1.2.** Deduplicates within one `agent_session` (run). Every new session
  is a new run, so a retry in a new process, a concurrent worker and a retry after a
  crash all run the tool again. Its README scopes the guarantee to "a given run"; this
  is a difference of scope, not a defect.
- **mycelium-runtime 1.38.8.** Safe in every case and setting. A killed call blocks the
  retry: with the default 1 h lease the retry waits (the harness stopped it after 60 s);
  after a 2 s lease it is hard-blocked, "manual reconciliation required". This matches
  the reference design (DESIGN.md credits mycelium).

Not tested: hosted services (the deduplex HTTP store, agentrelay's cloud version), and
any library's behaviour under real network partitions of its store.
