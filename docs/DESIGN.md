# Design: the reference protocol (B5)

This document describes the protocol that the reference core (M4) implements. Every
state transition and every row of the guarantee table below is meant to be tested:
by the simulator, by property tests, and by the five seeded bugs of B7. Where this
text and the code disagree, the code is wrong until the text is changed on purpose.

## Credit first

The closest prior design is **mycelium-runtime** (MIT; repository
https://github.com/mycelium-labs/mycelium). Its `sdk/docs/FAILURE_AND_THREAT_MODEL.md`
was read on 2026-12-16, from `main`, and may differ slightly from release 1.38.8.
Most of the ideas below are already in it:
- a boundary written durably before the external call;
- a fenced first claim with exactly one winner, and stale writes refused;
- fail closed when the store is down;
- ambiguous effects block instead of re-running;
- reconcilers, and a one-shot operator release.

Its headline claim is "at most one tool body run per transition, plus exactly one extra
run per provably not executed verdict". It does not claim exactly-once provider
execution.

oncecall does not claim to be new here. What it adds is placed differently (B2):
- the protocol runs as an MCP proxy in front of servers it does not own, so the key
  comes from configuration and arguments rather than from the application;
- it comes with a checker and an audit that measure what servers and frameworks
  actually do under the same faults;
- the reference core exists to be tested against those faults, including its own
  broken variants.

Other sources:
- Stripe's idempotency keys and "Stripe-like idempotency keys in Postgres" (recovery
  points, a completer);
- the AWS Builders' Library on retries (retry at one layer);
- FoundationDB and TigerBeetle on deterministic simulation;
- Jepsen on checking histories.

Links are in `docs/RELATED_WORK.md`.

## The five problems

1. **Identity.** When are two calls the same operation?
2. **Ambiguity.** A time-out does not say whether the effect happened.
3. **Atomicity.** The record and the effect live in different systems.
4. **Concurrency.** Two workers hold the same operation.
5. **Time.** Records expire, retries arrive late, and effects land late.

## Configuration per write tool

| Field | Meaning |
|---|---|
| `effect` | name of the effect, e.g. `payment` |
| `business_key` | argument fields that identify the operation, e.g. `invoice_id` |
| `scope` | `task` or `tenant`: how far a key reaches |
| `downstream_key` | how to pass a key to the service (argument name), if it takes one |
| `read_back` | a read tool and arguments that show whether the effect happened |
| `in_flight_bound` | longest time a sent request can still land (read-back case) |
| `irreversible` | needs approval before the first attempt |
| `rejected_text` | texts of answers that prove nothing happened, e.g. `*insufficient funds*` |
| `error_means` | any other error answer: `ambiguous` (default) or `not_executed` |
| `found_text`, `not_found_text` | how a look-up in words says yes or no |

## What an answer proves

| The service's answer | Conclusion |
|---|---|
| The arguments do not match the tool's `inputSchema` (checked before sending) | nothing sent, no record |
| A result | done, unless its text matches `rejected_text` |
| An error result or a JSON-RPC error | ambiguous, unless its text matches `rejected_text` |
| No answer | ambiguous |

An error proves nothing by itself: a server may act and then fail. The official TypeScript
SDK, for example, runs the tool, then checks its output, and answers with an error if the
output does not match the schema. Some servers also send an error as an ordinary result;
`rejected_text` is compared with every answer.

A look-up says found, not found or unclear. Without templates only a clear shape decides: a
list, a number, null, true or false, or an object with one list or count. Everything else is
unclear: a sentence, an error, a failed look-up. Unclear is held, never guessed.

## Identity

```
key = H(scope, effect, business fields)      if business_key is configured
      H(task, tool, canonical arguments)     otherwise
request_hash = H(tool, canonical arguments)
```

Canonical arguments are JSON with sorted keys and no insignificant whitespace.
- A business key makes "pay invoice 7" one operation, however the model phrases the
  other arguments.
- Without one, any change in the arguments is a new operation. That is safe for
  repeats and unsafe for rephrasing; the config is how a user closes the gap.
- Intended repeats (two instalments of the same amount) need business fields that
  tell them apart, such as an instalment number. Otherwise the second one is
  suppressed, and the world counts it as `suppressed` (T011a).

## Record and states

```
record = key, request_hash, state, attempt, lease_until, downstream_key, response, sent_at, note
state  ∈ {claimed, sent, done, failed, unknown}
```

`attempt` is the fencing token. Every write after the claim is a compare-and-swap on
`(key, attempt)`, so a worker whose lease was taken over can no longer write.

### Transitions

| From | Event | To | Condition and action |
|---|---|---|---|
| (none) | claim | `claimed` | atomic insert if absent; `attempt = 1`; lease set |
| `claimed` | write-ahead | `sent` | durable before the downstream call; `downstream_key` fixed here |
| `sent` | certain success | `done` | response stored |
| `sent` | certainly not executed (`rejected_text`) | `failed` | key reusable |
| `sent` | ambiguous (time-out, reset, any other error) | RECONCILE | |
| `claimed` | lease expired | take-over | CAS `attempt + 1`; no downstream call had started, so the new holder goes on to write-ahead |
| `sent` | lease expired | take-over, then RECONCILE | CAS `attempt + 1`; never a blind re-send |
| `failed` | new claim with same key | `claimed` | CAS `attempt + 1`; the arguments may differ, because nothing happened |
| `unknown` | operator release "not executed" | `failed` | CAS `attempt + 1`; the next call runs it once; `note` keeps who released it (`--by`) |
| `unknown` | operator release "completed" | `done` | CAS `attempt + 1`; the response is recorded as given by the operator |
| `done` | any | `done` | terminal; replays only |

### RECONCILE

| Service offers | Action | Outcome |
|---|---|---|
| keys (`downstream_key`) | send again with the **same** downstream key | `done` on success; still ambiguous after the retry budget → `unknown` |
| read-back only | wait until `sent_at + in_flight_bound`, then read | found → `done` (the response read back); not found after an error answer → `failed` with that error; not found after no answer → a new attempt; unclear → `unknown` |
| neither | none | `unknown`; held for a human; never retried automatically |

### A call, end to end

```
1 claim = insert if absent. Winner goes to 3.
2 loser: done, same request_hash      -> stored response, marked replayed
         different request_hash       -> conflict error, nothing executed (unless failed)
         lease valid                  -> wait until the caller's deadline, else "in progress"
         lease expired                -> take over (CAS on attempt); RECONCILE if it was sent
         failed                       -> take over and run
         unknown                      -> held, until a person releases it
3 write state=sent durably, then call downstream with a deadline and the key
4 as in the transition table
```

**Never:** a fresh key for the same intent; a retry at more than one layer (the proxy
retries, so a framework retry option must stay off); a guess.

## Guarantees

| The service offers | Guarantee | After an ambiguous failure | Assumptions |
|---|---|---|---|
| idempotency keys | at most one effect per key, and completion by safe re-send | re-send, same key | the service keeps keys at least as long as our record lives; it rejects or replays the same key |
| only a way to read back | at most one effect **if** in-flight time, plus any worker pause between the write-ahead and the send, stays under `in_flight_bound` | read back after the bound, then decide | a bounded in-flight time; a read-back that sees every committed effect. The simulator shows a duplicate when the bound is broken; that schedule is kept as a test (B7) |
| neither | at most one **attempt** | held for a human | none beyond the store |

Read-back is weaker here than in mycelium, which treats "not found" as unknown
(indexing lag). oncecall accepts the bound, because the audit cases have read-back
with no lag. The bound is a setting with a documented failure, not a proof. A
deployment that cannot bound in-flight time should configure the service as
"neither".

Across all rows:
- **Server down:** the proxy keeps running and reconnects with growing pauses. A call is
  refused before its claim ("nothing was sent"); a finished one is still replayed. A
  connection that was silent for a second is checked before a call uses it. An error or a
  time-out on one call never closes the connection, because others may be in flight on it.
- **Store down:** fail closed; the call is refused before anything is sent.
- **Irreversible tools:** a person approves before the first claim, with a queue and a
  command. The approval covers the exact arguments; a corrected call needs a new one.
  (The MCP revision's request-for-input mechanism is not used: clients differ.)
- **What a person sees:** a held record keeps a note with the tool, the values of the
  business key (of all arguments without one) and the reason, for `oncecall pending`. Other
  records have no note. Approvals live in the same store, so the commands work from another
  process, with Postgres from another machine.
- **Retention:** by default every record is kept. With `retention_days`, `done` and `failed`
  records are purged after that time, counted from the end of their last lease, together
  with the approvals of that age; `unknown`, `claimed` and `sent` records
  never expire on their own. A retry that arrives after its record was purged is a new
  operation to the caller. The simulator (`retry_after_expiry`) shows the
  consequence: with keys, the service still replays, as long as it keeps keys at
  least as long as the caller; with read-back or neither, the retry pays again. So
  the retention must exceed the longest time an agent may retry, and more so where
  the service has no keys.
- **Log:** every decision is appended to a hash-chained log (each entry carries the
  hash of the previous one), so a rewrite is detectable.

## Invariants the simulator checks (B7)

1. At most one effect per key in the guaranteed rows.
2. A success returned to the caller means exactly one effect.
3. No effect without a `sent` record before it.
4. A replay equals the first response.
5. Different business keys are never merged.
6. No record stays `claimed` forever (lease expiry and take-over).
7. The log chain verifies.
8. No record becomes `failed` after its effect (read-back within its bound, and neither).

## Alternatives rejected

| Alternative | Why not |
|---|---|
| Rely on `idempotentHint` and other tool annotations | They are hints by the MCP spec; the audit measures them, the protocol does not trust them |
| Retry in the framework (OpenAI Agents SDK `max_retry_attempts`, LangGraph `RetryPolicy`) | They re-send after an ambiguous failure and hand the model a success (`docs/FRAMEWORKS.md`); both frameworks' docs say to make effects idempotent first |
| Use the JSON-RPC request id as the key | After a broken stream a client re-issues the call with a new id (MCP 2026-07-28); a duplicate delivery keeps it. It identifies a message, not an operation |
| A fresh key per attempt | Turns every ambiguous failure into a possible second effect; the error the Stripe guide warns against |
| Write the record after the call | A crash between effect and record leaves no trace (seeded bug "no write-ahead `sent`") |
| Read-then-insert claim | Two workers both see "absent" (seeded bug "non-atomic claim") |
| Fail open when the store is down | Every outage becomes a window for duplicates (seeded bug "fail open") |
| Durable execution (Temporal and similar) for everything | Right when you own the workflow code; oncecall sits in front of tools you do not own. The README says when to use one instead |
| Exactly-once claims | Not achievable against a service with no keys and no read-back; the table says what holds instead |

## Where it lives

- `src/oncecall/core/`: keys, the pure protocol, stores (SQLite, Postgres) and the log.
- `src/oncecall/sim/`: the simulator and invariants.
- The proxy (M5) wires the core to MCP.
