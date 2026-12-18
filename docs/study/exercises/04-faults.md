# Exercise 4: fault injector

**Rebuild:** `src/oncecall/faults/injector.py`.
**Tests:** `uv run pytest -q tests/test_world_m1.py tests/test_world_scenarios.py`, then
`uv run oncecall matrix --seeds 20` and compare with the original.

## What it must do

Sit between a client and a simulated service and apply one of eight faults to a call:
`none`, `lost_response`, `timeout_after_commit`, `timeout_before_commit`, `late_commit`,
`error_after_commit`, `error_then_success`, `duplicate_delivery`. The service's
ground-truth record must show what really happened; the client sees only what the fault
lets through.

## Things to get right

1. "After commit" faults call the service first and then lie to the client; "before
   commit" faults never reach it.
2. `late_commit`: the client sees a time-out, and the first request commits *later*,
   possibly after the client's retry. This is the case that breaks naive read-back.
3. `duplicate_delivery` delivers the same request twice. Only a service that honours
   keys can stay safe here; read-back cannot tell two deliveries apart.
4. Same seed, same result (`test_same_seed_same_result`): every random choice comes from
   the seeded generator.

## Questions to answer afterwards

- Which faults can a careful client survive without server-side keys, and which not?
- Why is the ground truth kept where the client cannot read it?
