# The audited cases with the proxy in front: the plan

Written on 2026-12-21, before the first run. Anything changed later is listed under
"Changes" at the end, with the reason.

**Question.** Round 3 of the audit (`audit/results/round3.json`) sent each call to a real
server twice, and some servers acted twice. What happens to the same cases, on the same
servers and versions, when `oncecall proxy` stands in front with its default settings?

**Cases.** Every target in `audit/targets/` and every case in it: the same arguments,
setup and probe as in the audit. None of these tools takes an idempotency key.

**Settings.** The same for every tool, with nothing tuned per server: `offers = "neither"`,
no business key (so all arguments identify the call), and the defaults for everything else.
Only the tools under test are protected. The proxy runs in the checker's process, and its
store is in memory and new for each situation. Setup calls and probes go to the server directly. Two targets read
through the same SQL tool that they write with, and a protected tool answers an identical
second call from its store, so a probe sent through the proxy would see old data.

**Two situations per case,** each with a fresh value for `{tag}`:

| Situation | What happens | Expected |
|---|---|---|
| The reply is lost before it reaches the agent | The call runs through the proxy to its end. Then the same call is sent again | the second call is `replayed` |
| The reply is lost before it reaches the proxy | The server acts, and the proxy gets a time-out instead of the reply. Then the same call is sent again | both calls are `held` |

**What is recorded** for each: the verdict of the checker (`safe`, `repeats`, `no_effect`,
`error`, `no_probe`), and what the proxy said to the agent for the first and the second call.

**What counts.**
- A repeat: the verdict is `repeats`. One is enough to say that the proxy failed the case.
- A false success: the proxy said `executed` or `replayed`, and the verdict is `no_effect`
  although the audit saw an effect.
- Stopped: the audit saw a repeat, and the verdict is `safe`.
- A verdict other than `safe` or `repeats` is no evidence, and is reported as that.

**Rules.** One run of the workflow `audit.yml`, every result kept. A target that does not
start may be run once more; the file then says so. The figures come from
`audit/results/proxied1.json`, never by hand.

**What the result cannot show.**
- A second identical call on purpose is treated as a retry. The proxy cannot tell the two
  apart, and with these settings the second one does nothing. A business key or an
  argument that differs (an instalment number) is how a user tells them apart.
- `held` is not a result for the agent: a person has to look. A tool that is safe to repeat
  gains nothing from the proxy and would be held as well, so in practice only tools that
  repeat belong in the config.
- A tool that both reads and writes (a tool that runs any SQL) should not be protected as a
  whole: an identical read later gets the first answer.

## Changes

2026-12-21, after a trial of the runner on `filesystem`, `git` and `memory`, before the
first full run: each situation now starts with an empty store. The arguments of `git_reset`
hold no `{tag}`, so both situations sent the same call, and in the second one the proxy
answered from its store and nothing was reset. That is the first limit above, seen in
practice: `git_reset` is a tool that people call again on purpose with the same arguments,
so it does not belong in a proxy config without something that tells two calls apart.

2026-12-21, after the run (`audit.yml` run 50907120862, the only full run): the stored file
was written by a script from the lines that the job printed, because its artifact could not
be downloaded where the file was committed. Those lines hold the server, version, case,
situation, verdict and both answers. The other fields of a server come from `round3.json`,
which has the same versions. The workflow now prints the whole file as well.
