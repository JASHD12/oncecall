# Exercise 3: reconciliation

**Rebuild:** `_reconcile` in `src/oncecall/core/protocol.py`. The protocol is a pure
generator: it yields actions (`Send`, `ReadBack`, `Sleep`, `Cas`, ...) and the runner
performs them. You write no I/O.
**Tests:** `uv run pytest -q tests/test_core.py tests/test_sim.py`.

## What it must do

After an ambiguous outcome (time-out, reset, 5xx), or after taking over a `sent` record:

| The service offers | Do this |
|---|---|
| keys | send again with the **same** downstream key, with growing pauses, up to `resend_budget` times; success → `done`; certainly not executed → `failed`; budget spent → `unknown` |
| read-back only | wait until `sent_at + in_flight_bound`, then read; found → `done`; not found → `failed`, and a new attempt may follow |
| neither | `unknown`: hold for a person; never retry on your own |

## Things to get right

1. Never compute a new downstream key here (that is the seeded bug
   `fresh_key_after_timeout`).
2. In the read-back case, wait for the bound *from the moment the record was marked
   sent*, not from now. A worker pause between the write-ahead and the send counts too
   (`test_read_back_bound_must_cover_pauses`).
3. Every final state goes through `_finish`, which uses compare-and-swap; if it fails,
   another worker owns the record now.

## Questions to answer afterwards

- Why is "not found on read-back" only safe after the in-flight bound?
- Which schedule breaks the read-back guarantee, and which test keeps it visible?
- Why hold instead of retrying when the service offers neither?
