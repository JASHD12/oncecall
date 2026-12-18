# The reference against mycelium-runtime and library A

Five hard cases, the same simulated payment tool, effects counted in the ground truth
(method and full table: `docs/LIBRARIES.md`, data: `audit/results/libraries.json`,
2026-12-16). `safe` means at most one payment; it does not mean the call ended well.

| Case | reference (keys) | reference (neither) | mycelium-runtime 1.38.8 | library A (default) | library A (safest) |
|---|---|---|---|---|---|
| concurrent | safe | safe | safe | safe | safe |
| killed | safe | safe | safe | repeats | repeats |
| store_down | safe | safe | safe | safe | safe |
| other_args | safe | safe | safe | safe | safe |
| expired | safe | repeats | safe | repeats | safe |

## Why, case by case

- **concurrent** (two callers, one key, same moment). One payment in all three. The
  reference claims with an atomic insert; for the libraries the table shows the
  outcome, not the mechanism.
- **killed** (the process dies after the effect, before the record is finished). The
  reference wrote `sent` before the call, so the next worker knows a send may have
  happened and reconciles (same key, read-back or hold). mycelium-runtime blocks the
  retry too: with its default one-hour lease the retry waits; after a short lease it is
  hard-blocked for manual reconciliation. library A lets the next caller take over
  after the lease and run the function again; it cannot tell a worker that died before
  the effect from one that died after it.
- **store_down**. One payment in all three; the reference fails closed (no record, no
  call). What each library returned is in `libraries.json`.
- **other_args** (same key, other amount). No second payment and no silent replay in
  any of the three; the reference answers with a conflict.
- **expired** (a retry after the record expired). The reference with keys is safe
  because the *service* still knows the key; without keys nothing remembers the first
  payment, a limit DESIGN.md states. library A's records expire after 24 hours by
  default; with expiry off (`safest`) it passes. mycelium-runtime stayed safe in this
  case too.

## The trade-off to be able to explain

Blocking a killed operation is safe but needs a person or a reconciler; re-running it is
available but can pay twice. The reference picks by what the service offers: re-send
with the same key when it has keys, read back when it can, hold only when it has
neither. mycelium-runtime blocks always, library A re-runs always.
