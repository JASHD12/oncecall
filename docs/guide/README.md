# Make a write tool safe to retry

<!-- Fact skeleton (T175). The owner writes the wording (H22); every fact below has its
source, and every example is checked in CI (`make guide-examples`). -->

**Status: fact skeleton.** The facts, examples and sources are in place; the prose is
the owner's to write (H22).

A client that loses the answer to a tool call cannot tell whether the action happened.
If it sends the call again, the tool runs again unless the tool was built for that.
Each pattern below has a failing and a fixed MCP server of at most 40 lines in
[`examples/guide/`](../../examples/guide/), and `oncecall check` gives the result
declared in [`examples/guide/guide.toml`](../../examples/guide/guide.toml) for each of
them (CI job `guide-examples`).

> **What the MCP specification says (version 2026-07-28, the latest; read 2026-12-17, the first two points 2026-12-31).**
> - "If the response to a `tools/call` request is lost, the tool may already have run, and
>   calling it again can repeat its effects." (Tools page, added on 2026-12-28.)
> - A broken response stream loses the in-flight request; "to retry, clients send a new
>   request with a new request ID". (Until 2026-12-28 the changelog said that clients
>   **MUST** re-issue it.) Resumable streams (`Last-Event-ID`) and message redelivery were
>   removed in this version.
> - Over stdio, if the server process exits, "in-flight requests are simply lost and the
>   client can retry them against the fresh process".
> - `idempotentHint`: "If true, calling the tool repeatedly with the same arguments will
>   have no additional effect on its environment". Default false; meaningful only when
>   `readOnlyHint` is false. `readOnlyHint`: "If true, the tool does not modify its
>   environment". Default false.
> - "Clients **MUST** consider tool annotations to be untrusted unless they come from
>   trusted servers."
> - The specification defines no idempotency key: a retry is a new request with the same
>   arguments, so whether it repeats the effect is up to the tool.

## The patterns

### 1. Idempotency key stored with its result
- Fact: the tool takes a key and stores it with the result, in the same step as the
  effect; a call with a known key returns the stored result and does nothing.
- Failing: [`01-key-with-result/failing.py`](../../examples/guide/01-key-with-result/failing.py)
  accepts the key and ignores it: a same-key retry pays again (`fail`).
- Fixed: [`fixed.py`](../../examples/guide/01-key-with-result/fixed.py) (`pass`).
- Limits: a real service also checks that a reused key comes with the same arguments.
- Source to read before the wording (H22): AWS Builders' Library, "Making retries safe
  with idempotent APIs" (not reachable from the agent's environment on 2026-12-17).

### 2. Natural key or upsert
- Fact: when the client already has a unique reference (an order number, an invoice
  id), the tool can treat it as the identity of the action: a repeat is an upsert.
- Failing: [`02-natural-key/failing.py`](../../examples/guide/02-natural-key/failing.py)
  inserts on every call (`fail` with `--strict`).
- Fixed: [`fixed.py`](../../examples/guide/02-natural-key/fixed.py) (`pass` with `--strict`).
- Limits: it needs a reference the client chooses before the first call.

### 3. Conditional write
- Fact: the client sends the state it saw; the write applies only if the state is still
  the same (compare and set), so a retry after the first write finds the new state.
- Failing: [`03-conditional-write/failing.py`](../../examples/guide/03-conditional-write/failing.py)
  accepts the expected balance and never compares it (`fail` with `--strict`).
- Fixed: [`fixed.py`](../../examples/guide/03-conditional-write/fixed.py) (`pass` with `--strict`).
- Limits: the client must read the state first; a concurrent writer makes the retry
  report a conflict that it has to resolve.

### 4. Claim and commit with a lease
- Fact: the tool claims the key with a lease before the work and commits the result with
  the effect; a retry during the lease gets "in progress", one after the commit the
  stored result.
- Failing: [`04-claim-and-commit/failing.py`](../../examples/guide/04-claim-and-commit/failing.py)
  holds a lock only while it works: a retry after the first call finished runs again (`fail`).
- Fixed: [`fixed.py`](../../examples/guide/04-claim-and-commit/fixed.py) (`pass`).
- When it cannot help: if the lease expires while the first attempt still runs (or after
  it reached an outside service and crashed before the commit), a retry takes over and
  the effect can happen twice; the lease must outlast the slowest attempt, and an outside
  effect still needs a key or a read-back there. `oncecall check` runs one call after
  another, so the examples do not show the concurrent case.

### 5. Read back before a retry
- Fact: a read tool that finds an action by the client's reference lets a careful
  client (or the oncecall proxy, `offers = "read_back"`) look before it sends a retry.
- Failing: [`05-read-back/failing.py`](../../examples/guide/05-read-back/failing.py) has
  no read tool: neither a client nor the check can tell (`inconclusive`).
- Fixed: [`fixed.py`](../../examples/guide/05-read-back/fixed.py) adds
  `find_payments(reference)`. The retry itself still repeats; the check reports it and
  passes, because the tool does not claim otherwise (`pass`).
- Limits: a read can come before a late commit (`--fault late_commit`).

### 6. Honest `idempotentHint` and `readOnlyHint`
- Fact: clients may decide whether to retry from these hints; a false one makes a retry
  look safe. `oncecall check` fails a tool whose hint a retry disproves.
- Failing: [`06-honest-hints/failing.py`](../../examples/guide/06-honest-hints/failing.py)
  claims `idempotentHint` and repeats (`fail`).
- Fixed: [`fixed.py`](../../examples/guide/06-honest-hints/fixed.py) declares what it does
  (`pass`; the repeat is reported).
- Source: the specification's tool annotations (box above).

### 7. What a client should retry at all
- Fact: a client can retry without asking only what is read-only or truly idempotent
  (pattern 1 to 3, or a true hint); everything else needs a read-back (pattern 5) or a
  person.
- Failing: [`07-what-to-retry/failing.py`](../../examples/guide/07-what-to-retry/failing.py)
  gives a client nothing to decide with, and a plain retry sends twice (`fail` with
  `--strict`).
- Fixed: [`fixed.py`](../../examples/guide/07-what-to-retry/fixed.py) asks for a
  `reminder_id` and says so in a true hint (`pass` with `--strict`).

## Integration paths

- **Python MCP servers:** the examples above use the official MCP Python SDK; test your
  own with `oncecall check` or `oncecall.testing.assert_retry_safe` (README), and wrap a
  call to an outside service with `oncecall.once` (README, "The proxy").
- **Java services:** a reference service in Java is planned after the launch (T186).
- **Agent frameworks:** which layer retries, measured per framework and option:
  [docs/FRAMEWORKS.md](../FRAMEWORKS.md).

## Sources

In [docs/SOURCES.md](../SOURCES.md), dated: the MCP specification 2026-07-28 (changelog
item 9, Streamable HTTP and stdio transports, tool annotations, schema). Still to read:
the AWS Builders' Library article on idempotent APIs (pattern 1).
