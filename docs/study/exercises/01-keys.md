# Exercise 1: key derivation

**Rebuild:** `src/oncecall/core/keys.py` (four functions).
**Tests:** `uv run pytest -q tests/test_core.py -k "canonical or business or downstream or missing"`,
then the whole of `tests/test_core.py`.

## What it must do

- `canonical(arguments)`: the same dictionary always gives the same string, whatever
  the key order or spacing.
- `request_hash(tool, arguments)`: identifies the exact request. Same operation key
  with another hash means "same key, different arguments": a conflict, never a replay.
- `operation_key(tool, arguments, task=..., business_key=..., scope=..., tenant=...)`:
  identifies the *intended* operation.
  - With business-key fields (say `invoice_id`), a rephrased call for the same invoice
    is the same operation.
  - Without them, any change in the arguments is a new operation.
  - A business-key field missing from the arguments is an error, not a silent fallback.
- `downstream_key(key)`: the idempotency key sent to the service. Fixed per operation,
  never per attempt.

## Things to get right

1. Hash parts with a separator, so `("ab", "c")` and `("a", "bc")` differ.
2. Put a domain tag in each hash ("request", "business", "arguments", "downstream"), so a
   value from one family can never equal a value from another.
3. The downstream key must not reveal the operation key's inputs; hash it again.

## Questions to answer afterwards

- Why is the JSON-RPC request id not a usable key? (DESIGN.md, "Alternatives rejected")
- What goes wrong with a fresh key per attempt?
- When should `scope` be `tenant` rather than `task`, and what does that cost?
