# Bugs found by the simulator

Every failing schedule the simulator finds is listed here with its seed, the service
mode, the violated invariant (DESIGN.md), the cause and the fix. Each one is then kept
as a regression test in `tests/test_sim.py`. `nightly-sim.yml` runs 5,000 seeds per
mode each night, on a new block of seeds each run.

The five seeded bugs of B7 are not listed here: they are deliberate, and
`test_each_seeded_bug_is_caught` checks that the simulator finds each one.

| Date | Mode | Seed | Invariant | Cause | Fix |
|---|---|---|---|---|---|
| 2026-12-16 | read_back | 1715, 1937 (6 of 3,000) | I1, I2 | With late commits up to 0.9 of `in_flight_bound` and pauses of up to 2 s between the write-ahead and the send, a commit can land after the read-back. The read-back finds nothing, the protocol sends again, and the payment happens twice | Not a code bug, a limit of the read-back row: the bound must cover pauses before the send as well as in-flight time (DESIGN.md). Guaranteed runs keep late commits at or under half the bound (`late_commit_max = 0.5`); `test_read_back_bound_must_cover_pauses` keeps seed 1715 as a regression test |
