# When to use durable execution instead

Temporal, Restate and DBOS make *your own workflow code* survive crashes: they record
each completed step and, after a failure, resume from the last recorded one. That is a
better tool than oncecall when you own the workflow and want the whole multi-step
process to be durable. It does not remove the problem oncecall tests, because each of
them can run a step's side effect again if the failure happens before the step's
result is recorded. All three say so and ask for idempotent steps:

- **Temporal**, on Activities: "We recommend that it be idempotent, so retries can be
  processed without duplicate side effects." A failed Activity attempt is retried
  according to its Retry Policy. (docs.temporal.io/activities, read 2026-12-16)
- **Restate**, on durable steps (`ctx.run`): a failed step is retried; if a connection
  drops, the old attempt's "side effects still happen"; and "calls that are not
  idempotent still need an idempotency key", for example one built from the invocation
  id. (docs.restate.dev/develop/ts/durable-steps, read 2026-12-16)
- **DBOS**, built on Postgres: "once a step completes and is checkpointed, it is never
  re-executed", but a step interrupted before its checkpoint is retried, and "Steps
  should be idempotent, meaning it should be safe to retry them multiple times."
  (docs.dbos.dev/architecture, read 2026-12-16)

## How to choose

| Situation | Use |
|---|---|
| You own a multi-step business process and its code | durable execution |
| An agent calls tools you do not own (third-party MCP servers) | oncecall's proxy, in front of the tools |
| Inside a durable step that calls a payment API | the API's idempotency key, derived from the step; oncecall's decorator if you want the record, the read-back and the hold |
| The service offers neither keys nor read-back | none of these can promise one effect; hold for a person |

They combine: the durable engine decides *that* a step must run again; oncecall decides
whether running it again is safe and, if not, holds it.
