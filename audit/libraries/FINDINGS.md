## What the rows mean (round 4, 2026-12-16)

Read with care: a `safe` verdict means at most one payment, not that the call ended
well. Several libraries stay safe in the `killed` case only by blocking every retry.

- **library A.** `killed` repeats in both settings: when the worker dies after the
  effect and before it records completion, its lease runs out and the next caller runs
  the function again. Everything else held. Details are withheld until the maintainers
  have had 14 days (plan rule 9).
- **library E.** By default a killed call is never taken over: every retry waits and
  fails, so the effect happens once but the caller gets no result. With a short
  take-over setting the handler runs again and `killed` repeats; with a business key a
  retry with another amount gets the first result (`silent_replay`). Details are
  withheld until the maintainers have had 14 days (plan rule 9).
- **deduplex 0.1.0.** A killed call leaves the key in progress for its TTL (24 h); every
  retry raises `DuplicateInProgressError` until then. After the TTL the key is free and
  the effect repeats (`expired`). The key is whatever the caller derives: from all
  arguments, another amount is a new action (`repeats`); from the invoice alone, another
  amount gets the first result (`silent_replay`). The README asks the caller to choose.
- **agentrelay 0.1.2.** Deduplicates within one `agent_session` (run). Every new session
  is a new run, so a retry in a new process, a concurrent worker and a retry after a
  crash all run the tool again. Its README scopes the guarantee to "a given run"; this
  is a difference of scope, not a defect.
- **mycelium-runtime 1.38.8.** Safe in every case and setting. A killed call blocks the
  retry: with the default 1 h lease the retry waits (the harness stopped it after 60 s);
  after a 2 s lease it is hard-blocked, "manual reconciliation required". This matches
  the reference design (DESIGN.md credits mycelium).

Not tested: hosted services (the deduplex HTTP store, agentrelay's cloud version), and
any library's behaviour under real network partitions of its store.
