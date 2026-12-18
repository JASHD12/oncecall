# System design: make agent actions safe to retry at scale

The interview question, answered in the order an interviewer usually pushes. Each step
points to where oncecall does it, so you can show code rather than only talk.

## 1. Pin down the problem

An agent calls a tool with a side effect (pay, order, send). Something in the chain
retries after an *ambiguous* failure: the model, the framework, the protocol client or
the network. Ambiguous means the caller cannot know whether the effect happened: a
time-out after the service committed, a dropped response, a 5xx after the commit, a
request that commits late, a request delivered twice.

Requirements to state out loud:
- At most one effect per *intended* operation, where the service makes that possible.
- When it is not possible, say so and stop, rather than guess.
- A retry of a finished operation gets the first answer back.
- Works in front of tools we do not own (third-party MCP servers, APIs).

## 2. Identity: what is "the same operation"?

Not the request id (a client re-issues a call with a new id after a broken stream).
Not "any call with these exact arguments" (the model rephrases: amount `100` vs `100.0`,
an extra note field). Use business-key fields per tool, such as the invoice id, scoped
to a task or a tenant, and fall back to the canonical arguments when there are none.
Keep a second hash of the exact request: same key with other arguments is a conflict,
never a silent replay. → `core/keys.py`, [exercise 1](exercises/01-keys.md).

## 3. A record per operation, written before the call

States: `claimed → sent → done | failed | unknown`. The claim is an atomic insert; the
`sent` record is written *before* the downstream call (write-ahead), together with the
downstream idempotency key. Without the write-ahead, a crash between the effect and the
record leaves no trace. Every later change is a compare-and-swap on an `attempt`
counter, so a worker whose lease was taken over cannot overwrite the new holder.
→ `core/protocol.py`, `core/store.py`, [exercise 2](exercises/02-claim.md).

## 4. What to do after an ambiguous failure depends on the service

| The service offers | Action | Guarantee |
|---|---|---|
| idempotency keys | re-send with the same key | at most one effect per key |
| a way to read back | wait out the in-flight bound, read, then decide | at most one effect if in-flight time stays under the bound |
| neither | hold for a person | at most one *attempt* |

This table is the heart of the answer: exactly-once is not achievable against a service
that offers neither, so say what holds instead. → `docs/DESIGN.md`, "Guarantees";
[exercise 3](exercises/03-reconcile.md).

## 5. Concurrency and crashes

Two workers, one key: the atomic claim picks one; the other waits under the lease, then
gives up or takes over. A worker that dies: its lease expires, another takes over with
compare-and-swap, and if the record says `sent` it *reconciles* instead of re-sending
blindly. The store being down: fail closed; sending anyway turns every outage into a
duplicate window.

## 6. Storage at scale

One row per operation, keyed by the operation key: it partitions cleanly by key, so a
sharded Postgres or a key-value store with conditional writes works. Rows in
`done` or `failed` can be purged after a retention window that is longer than the
longest retry; `unknown` and in-progress rows are never purged automatically. The
service must keep its own idempotency keys at least as long as our record lives;
otherwise a late retry after both expired is a new operation (`expired` case,
`docs/LIBRARIES.md`).

## 7. Where it runs

As a proxy in front of an MCP server (no agent code changes), as a decorator on a
Python tool function, or as middleware. The proxy adds a few milliseconds per call
(`docs/OVERHEAD.md`).

## 8. How you know it works

- A deterministic simulator runs many seeded schedules (delays, losses, duplicates,
  crashes, pauses) and checks seven invariants (`docs/DESIGN.md`).
- Five seeded bugs, each a classic mistake, must each be caught.
- An external checker (`oncecall check`) counts effects in the service's own state,
  never in what the caller was told.

## 9. What you would say you did not solve

Services with neither keys nor read-back; a read-back bound broken by a long pause
(kept as a failing schedule in the tests); duplicate delivery against a service
without keys; multi-step transactions across services (use sagas or durable execution,
see [durable-execution.md](durable-execution.md)).
