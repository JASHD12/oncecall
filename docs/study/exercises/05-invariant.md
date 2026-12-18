# Exercise 5: one simulator invariant

**Rebuild:** invariant I3, "no effect without a `sent` record before it", in
`src/oncecall/sim/engine.py` (the check inside `_send`).
**Tests:** `uv run pytest -q tests/test_sim.py -k seeded_bug`.

## What it must do

When the simulator performs a `Send`, look up the operation's record in the store. If it
is missing or not in state `sent`, record a violation:
`I3 send without a sent record: ...`.

## Things to get right

1. Check at the moment of the send, not at the end: at the end the record has moved on.
2. With the check removed, `test_each_seeded_bug_is_caught[no_write_ahead]` must fail,
   or only pass through another invariant by luck. Try it: that is how you know the
   invariant does its job.
3. The reference must stay clean over many seeds:
   `uv run pytest -q tests/test_sim.py -k "reference or property"`.

## Questions to answer afterwards

- Why does the write-ahead record have to be durable *before* the downstream call?
- Which other invariant would catch a missing write-ahead later, and why later?
- How does the simulator make a schedule reproducible from a seed?
