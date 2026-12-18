# Exercise 2: claim under concurrency

**Rebuild:** the `claim` and compare-and-swap (`cas`) methods of the SQLite store in
`src/oncecall/core/store.py`; if you have Postgres, the same in `store_postgres.py`.
**Tests:** `uv run pytest -q tests/test_core.py -k "claim or concurrent or lease"`. The
Postgres test runs when `ONCECALL_TEST_POSTGRES_URL` is set (CI sets it).

## What it must do

- `claim(record)` inserts the record if no record has that key, in one atomic step, and
  says whether this caller won. The loser gets the record that is there.
- `cas(key, expected_attempt, new_record)` replaces the record only if its `attempt` is
  still `expected_attempt`. Every state change after the claim goes through it, so a
  worker whose lease was taken over cannot overwrite the new holder.

## Things to get right

1. A read followed by an insert is the seeded bug `non_atomic_claim`: two workers both
   read "absent". Use `INSERT ... ON CONFLICT DO NOTHING` (or a primary-key violation)
   and look at the row count.
2. The fifty-thread test (`test_postgres_fifty_concurrent_claims_have_one_winner`) must
   show exactly one winner, every time.
3. If the store cannot be reached, raise `StoreDown`. The protocol fails closed on it;
   the seeded bug `fail_open` sends anyway.

## Questions to answer afterwards

- Why does the compare-and-swap check `attempt` and not the state?
- What isolation level do you need in Postgres for this, and why is it enough?
- What happens to an operation whose record is purged while it is in progress?
