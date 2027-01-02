# oncecall

[![CI](https://github.com/JASHD12/oncecall/actions/workflows/ci.yml/badge.svg)](https://github.com/JASHD12/oncecall/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green)](LICENSE)
[![oncecall check of the practice payments server, made by CI](docs/media/check-badge.svg)](docs/media/check-badge.md)

**Did your AI agent just run that action twice?** Test whether an interrupted tool call
is safe to retry.

[You are the agent: what now?](https://jashd12.github.io/oncecall/decide/) · [Replay the payment](https://jashd12.github.io/oncecall/) · [Inspect the benchmark](https://jashd12.github.io/oncecall/explore/) · [Engineering decisions](https://jashd12.github.io/oncecall/review/)

![A terminal: oncecall demo shows a retried payment made twice, then once through the oncecall proxy; oncecall check prints a result table for a simulated payments server](docs/media/terminal.svg)

```bash
uvx oncecall-mcp demo
uvx oncecall-mcp check --preset payments \
  --stdio "oncecall world --service payments --mode keys"
```

This needs [uv](https://docs.astral.sh/uv/). The package is `oncecall-mcp`; the command is
`oncecall`. The first line tells the story offline in seconds. The second tests a practice
server: a simulated payments service, served over MCP by oncecall itself. It prints
`repeats` for a retry without a key and still ends in `result: pass`, because a retry with
the same key is safe. Add `--strict` if a retry without a key must be safe too; this check
then fails. For your own server, install the command (`uv tool install oncecall-mcp`, then
follow uv's hint if `oncecall` is not on your PATH); `init` drafts the config from the tool
list (it calls no tool); fill in what it marks `TODO`, then check a test instance:

```bash
oncecall init --url http://127.0.0.1:8000/mcp        # writes oncecall.toml
oncecall check --url http://127.0.0.1:8000/mcp --config oncecall.toml
```

In your tests:

```python
from oncecall.testing import assert_retry_safe


def test_pay_invoice_is_retry_safe():
    assert_retry_safe(my_mcp_server, "oncecall.toml")
```

<!-- numbers:start -->
- **MCP servers:** in an audit of 13 servers, a retry after a lost response repeated the effect in 15 of 50 write-tool cases (round3, 2026-12-16).
- **Agent frameworks:** 9 of 57 cases repeated the effect (2026-12-16).
- **IdempotencyBench with a real model** (Claude Haiku 5.5, 3 agent frameworks): 1 repeated effect in 768 episodes; 1 of 192 without any protection.
<!-- numbers:end -->

**What it does not promise.** A check reports what it saw on the cases you configured,
against the faults it injects; it never says a server is safe in general. Where a
service offers neither a key nor a way to look an action up, no client can tell a lost
response from a lost call: the oncecall proxy then holds the call for a person instead
of guessing. Run `check` only against test instances: it really calls the write tools.

More: the [audit of open-source MCP servers](docs/AUDIT.md), a field guide for
server authors, [make a write tool safe to retry](docs/guide/README.md), the
[method and its limits](docs/DESIGN.md), and a guided tour of the same story on the
[demo site](https://jashd12.github.io/oncecall/tour/). Every number above is computed from
the stored results by `uv run oncecall site-data`, and a test fails if this file and the
results disagree. Status: research prototype, on PyPI as
[`oncecall-mcp`](https://pypi.org/project/oncecall-mcp/) (the recording above was made by
`scripts/record_terminal.py` from a real run).

## Try it

- **In CI**, with the GitHub Action in `action.yml` (below, "Checking an MCP server").
- **On the demo site**: a guided demo, the results explorer (`/explore`), the
  playground and practice MCP servers to point the checker or your own agent at. The
  site and the API run as one container (`docker/space.Dockerfile`, tested in CI) for
  a Hugging Face Space, and the same pages on
  [GitHub Pages](https://jashd12.github.io/oncecall/) play recorded runs while the
  Space sleeps (docs/OPERATIONS.md).
- **The data**: every result as JSON lines with a data card, in the
  [dataset on the Hugging Face Hub](https://huggingface.co/datasets/Jash700/oncecall-runs)
  (`make dataset` builds the same files; `make dataset-check` recomputes the numbers
  above from the published ones).

## The problem

An AI agent calls a tool that has a side effect: pay an invoice, place an order,
send an e-mail. The call times out, but the action had already happened.
Something retries: the model, the agent framework or the protocol client. The
customer pays twice.

oncecall tests for this, in four parts:

1. `oncecall check`: test any MCP server. Call each write tool, lose the
   response, send the call again, and count how often the effect happened.
2. An audit: the same faults applied to open-source MCP servers, protection
   libraries and agent frameworks, each finding with a one-command reproduction,
   reported to maintainers first.
3. A small reference implementation, which proves the test bench catches real
   bugs.
4. A replication of the open IdempotencyBench through several agent frameworks.

This project does not claim to be the first to study the problem. See
[docs/RELATED_WORK.md](docs/RELATED_WORK.md) for what others have shown and built.

## What works today

A deterministic simulated world (milestone M1): a payments service in four
modes (`no_keys`, `lookup_only`, `keys`, `keys_fresh_after_5xx`), a fault
injector with eight faults, and two scripted clients that use no language model:
a blind retrier and a careful client that keeps one key per intended effect and
reads back before it repeats anything.

The same services also run as MCP servers (official MCP Python SDK), over stdio or
Streamable HTTP:

```bash
uv sync
uv run oncecall matrix --seeds 20
uv run oncecall world --service payments --mode keys --transport http --port 8000
make check
```

`oncecall matrix` prints, for each fault, how many runs repeated the payment.
Every number comes from the simulated ground-truth record, not from what the
client was told. Nothing here touches a real payment, order or e-mail service.

## Checking an MCP server

A first config without writing one by hand: `oncecall init --url <server>` (or
`--stdio <command>`) calls `tools/list` and no tool, and writes a draft `oncecall.toml`
with one entry per tool not marked read-only, arguments from each input schema, a
probe proposed by pairing names, and `TODO` where it cannot propose one (`check`
refuses the file until they are gone). Read the draft and run `check` only against a
test instance. How far the draft gets on the audited servers: `docs/INIT.md`.

`oncecall check` calls each configured write tool, treats the response as lost, and
calls again the way an MCP client must: a new request with the same arguments. A
probe (a read tool, or a file the server writes) counts the effects. If the tool
takes an idempotency key, a second round retries with the same key. It also reports
when a tool declares `idempotentHint` or `readOnlyHint` and a retry repeated it.

```bash
uv run oncecall world --service payments --mode keys --transport http --port 8000 &
uv run oncecall check --url http://127.0.0.1:8000/mcp --config docs/examples/check-payments.toml
```

```
tool                retry, no key   retry, same key   hints     notes
pay_invoice         repeats         safe              ok

result: pass
```

A run has one of four results, the highest that applies:

| result | exit | when |
|---|---|---|
| `error` | `2` | the config is invalid or the run could not execute (e.g. the server is down) |
| `fail` | `1` | a declared hint is false or a same-key retry repeats the effect; with `--strict` also a repeated keyless retry |
| `inconclusive` | `3` | a required round gave no evidence: the probe saw no effect (`no_effect`), failed or changed by itself (`error`), or there is none (`no_probe`) |
| `pass` | `0` | every required round gave evidence and none failed |

A run that observed nothing never passes. A tool marked `optional = true` in the config
never makes a run inconclusive; a round that does not apply (`not_applicable`, e.g. a
same-key round for a tool without a key argument) is not required.

`--json` prints the run as JSON (`"schema_version": "1"`, schema in
`src/oncecall/check/schema/check-report-1.json`); `--report` writes it as Markdown, HTML
or JSON. Both are meant to be shared: an address loses its user, password and query
string, a stdio command is shown by its program name only (`--show-command` shows all
of it), and values of arguments whose names look like secrets (token, key, secret,
password, authorization) are masked, also inside notes and error messages.

With `--url`, `--fault duplicate_delivery` and `--fault late_commit` add two harder
cases. The checker starts a local fault proxy and sends the call under test through it.
- `duplicate_delivery`: the same request (same JSON-RPC id) reaches the server twice.
- `late_commit`: the client sees a time-out, calls again, and its first request
  reaches the server after the retry.

Probes still read the server directly:

```
tool                delivery fault                    verdict
pay_invoice         duplicate_delivery                repeats
pay_invoice         duplicate_delivery, same key      safe
pay_invoice         late_commit                       repeats
pay_invoice         late_commit, same key             safe
```

A same-key repeat under either fault is also a `fail`. The deliveries are
sequential: two requests in flight at the same moment are a test of the caller's own
store (M4), not of the server.

For the simulated services, `--preset payments|orders|email` replaces `--config`.
`--json` prints the result as JSON, and `--report FILE` writes a report to share
(Markdown, or a self-contained page if the name ends in `.html`): the table, what each
verdict means, the command that reproduces it, the version and the date.

As a GitHub Action (`action.yml` at the root of this repository):

```yaml
- uses: actions/checkout@v7
- uses: JASHD12/oncecall@v0.1.2
  with:
    stdio: python -m my_mcp_server    # or url: http://127.0.0.1:8000/mcp
    config: oncecall.toml             # tools and probes, as in docs/examples/
    strict: "true"
```

With `badge: oncecall-badge.svg` it also writes a badge of what was seen (`1 of 2
repeat`, or `inconclusive` in grey; never "safe"), as at the top of this file
([how it is made](docs/media/check-badge.md)). It writes the table to the job summary
and uploads the report; CI job `action` runs it
against the simulated world (passes with keys, fails as expected without).

From your own tests, or in CI ([example workflow](docs/examples/github-actions.yml)):

```python
from oncecall.testing import assert_retry_safe


def test_pay_invoice_is_retry_safe():
    assert_retry_safe(my_mcp_server, "oncecall.toml")
```

### Practice servers

The demo also serves the simulated services as MCP servers for anyone to try. The
playground's "Make a practice sandbox" button gives an address and the command, for
example:

```bash
uv run oncecall check --url https://<demo>/practice/<sandbox>/payments/keys/mcp --preset payments
```

Each sandbox is its own world for a limited time (limits in
docs/OPERATIONS.md). Every effect is simulated. The demo does not check other servers.

## The proxy

`oncecall proxy` sits between an agent and an MCP server. For each protected tool it
claims the operation in a store before it forwards the call, and settles it after.
A retry of the same operation gets the stored result instead of a second effect. When
it cannot tell whether a call ran, it holds the call and says so, rather than guess.

> **Use `0.1.1` or later for the proxy** (published versions:
> [docs/RELEASES.md](docs/RELEASES.md)). In `0.1.0` an error answer counts as "nothing
> happened", although a server may act and then answer with an error, so a retry can repeat
> the effect; a look-up can also be misread
> ([what was wrong](docs/release-notes/0.1.1.md)). With `0.1.0`, set
> `error_means = "ambiguous"` for every protected tool and use `offers = "keys"` or
> `"neither"`; unclear calls are then held for a person.

```bash
uv run oncecall world --service payments --mode keys --transport http --port 8000
uv run oncecall proxy --config docs/examples/proxy-payments.toml \
    --upstream-url http://127.0.0.1:8000/mcp --transport http --port 8100
uv run oncecall pending --config docs/examples/proxy-payments.toml
```

Per tool, the config says what the service offers (`keys`, `read_back` or `neither`),
which arguments name the operation, and whether the tool needs a human approval. An error
answer proves nothing, because a server may act and then fail. So name a tool's ordinary
refusals in `rejected_text`, for example `"*insufficient funds*"`: the agent then gets the
refusal and may correct the call. Any other error is looked up, sent again with the same
key, or held. If a look-up answers in words, `found_text` and `not_found_text` say what
they mean. All settings are in
[`proxy/config.py`](src/oncecall/proxy/config.py).

The proxy cannot tell a retry from a second order that is wanted and looks the same. A call
with the same arguments (or the same `business_key` fields) gets the first answer again,
marked `replayed` in `_meta`, and does nothing. So give each order an argument that differs,
such as an order or instalment number, and name it in `business_key`.

If the server needs a key, name the environment variable that holds it, never the key
itself. `check` and `init` take the same options:

- `--header Authorization=API_AUTH` sends the value of `API_AUTH` as that HTTP header;
- `--pass-env API_KEY` gives the variable `API_KEY` to a server that is started as a
  command. Without it, a started server sees none of your variables.

A login in the browser (OAuth) is not supported. The proxy also passes on the server's
resources, prompts, completions and instructions, and reconnects when the server
restarts. It does not pass on what the server asks of the client (such as sampling or
questions to the user), subscriptions, progress and log messages.
`mode = "observe"` forwards everything and only logs what it would have done.

`oncecall pending` lists what waits for a person: held calls and calls of an
`irreversible` tool. The refusal that the agent gets contains the full command, either
`oncecall release KEY --verified not-executed|completed` after a check of the service or
`oncecall approve KEY --by NAME`; `12` characters from the start of a key are enough. Set
`store` to keep the records and approvals: a file name for SQLite, or `"postgresql://..."`
for Postgres. Without it they are only in memory, so after a restart of the proxy a retry
can repeat the effect.
`retention_days` deletes finished records after that time; without it all are kept.

`make proxy-e2e` runs the check below in CI: the same lookup-only payments service, called
directly and through the proxy.

| delivery fault | direct | through the proxy |
|---|---|---|
| retry after a lost response | repeats | safe |
| duplicate delivery | repeats | safe |
| late commit (504, then commits) | repeats | safe |

For a Python function rather than an MCP server, the same core is a decorator:

```python
from oncecall.core.store import SQLiteStore
from oncecall.once import Held, once


@once(
    SQLiteStore("oncecall.db"),
    offers="keys",
    key_argument="idempotency_key",
    business_key=["invoice_id"],
)
def pay_invoice(
    invoice_id: str, amount_cents: int, idempotency_key: str | None = None
): ...  # call the payment API, passing idempotency_key
```

A second call for the same invoice returns the stored result. If the outcome cannot
be known, it raises `Held` instead of paying again. Async functions work the same way.

<!-- overhead:start -->
The proxy adds about 5.35 ms per call (median of 300 calls).
<!-- overhead:end -->
It is measured by `uv run oncecall overhead` (in CI on every push) and written to
[docs/OVERHEAD.md](docs/OVERHEAD.md).

The design and its limits are in [docs/DESIGN.md](docs/DESIGN.md). Other libraries that
protect side effects were run on the same five hard cases with
`oncecall libraries` ([docs/LIBRARIES.md](docs/LIBRARIES.md)).

## Audit

`docs/AUDIT.md` applies the same test to other people's MCP servers, pinned and run
against temporary local back ends. Round 1 covers the three official reference
servers with write tools. Round 2 covers ten servers chosen by downloads in the last
month (`audit/SELECTION.md`). Round 3 adds the next three eligible servers
(Serena, Qdrant in local mode, Redis) and keeps the round 2 rows; its counts are in
the summary line of `docs/AUDIT.md`, computed from `audit/results/round3.json`.
Rebuild it with `uv run oncecall audit` (needs Node and network for the pinned
packages; the MongoDB and Redis targets need local services, see
`.github/workflows/audit.yml`).

One row from an installed package, no clone needed: `oncecall reproduce sqlite` runs
the pinned server in a throwaway directory and a temporary home, prints the row and
says whether it equals the published one; `oncecall reproduce --list` shows every
target and what it needs on your machine (Node, uv, a local database). CI reproduces
`filesystem` and `sqlite` from the wheel on every push.

## Replication on IdempotencyBench

`oncecall bench` runs [IdempotencyBench](https://github.com/gssanjana4/idempotencybench)
(pinned commit, its own MCP server and scoring) with a real model through three
adapters (a plain loop, LangGraph, the OpenAI Agents SDK) under four conditions: no
protection, a "check first" prompt, a key the model must supply, and `oncecall
proxy`. The design was fixed beforehand in `bench/PREREGISTRATION.md`, the cost in
`docs/COSTS.md`. The result is the last line at the top of this page: with Claude
Haiku 5.5 the effect almost never repeated, because the model read back with the
benchmark's own tool before retrying, so the protections had nothing to prevent.
Details, limits and tables: [docs/REPLICATION.md](docs/REPLICATION.md), rebuilt from the
stored results with `make replication-report`. `make bench-dry` runs the pipeline with
a scripted stand-in model at no cost.

## Which layer retries?

`docs/FRAMEWORKS.md` runs agent frameworks and protocol clients against the simulated
payments service behind a fault proxy, with a scripted model that asks once. It shows
which retry settings send the call again after a timeout, a dropped stream or a 502,
and what the model is told afterwards. Rebuild it with `uv run oncecall frameworks`.
In this round only explicit retry options sent the payment again; the clients
themselves did not. One client line hung after a dropped stream: the `mcp` 1.x client
used by the archived langchain-mcp-adapters (a session read timeout ends the hang).
A second round, declared before it ran (`audit/frameworks/ROUND2.md`), compared each
framework's newest release and an older one (rule in that file) with the first round's
versions: no version changed how often the call arrived or the payment happened. A
LangGraph retry policy did repeat a payment when an error came after the tool had
returned, in every version run.

## What each tool checks

Other tools look at the same problem from other sides. Each cell below comes from the
tool's own files or a run, noted in `docs/SOURCES.md`; more in
[docs/RELATED_WORK.md](docs/RELATED_WORK.md).

<!-- neighbours:start -->
| Tool | What it tests | Counts effects in the backend's own state | Faults | Runs in CI | Ever says "safe" | Licence | Last release |
|---|---|---|---|---|---|---|---|
| **oncecall** | MCP servers (yours, or pinned open-source ones); also key, read-back and proxy protections, and agent frameworks | Yes, through the server's own read tools, or a probe that reads the backend | Lost response; time-out before or after the commit; late commit; error after the commit; duplicate delivery | Yes: a GitHub Action and exit codes 0 to 3 | Not as a verdict: a check says `pass`, `fail`, `error` or `inconclusive`, the badge never says "safe"; tables call a retry that stayed at one effect "safe" | MIT | 0.1.2, 2027-01-01 |
| [SafeSink](https://github.com/virajsabhaya23/safesink) | MCP servers: whether observed effects match the declared annotations | Through observers it owns: a filesystem sandbox, a read-only SQLite query, an allowlisted HTTP JSON GET | A repeated identical call; a dropped first result followed by a second call (ambiguous-result mode) | Yes: exit codes 0, 2, 3, a GitHub Actions summary | No: `pass`, `fail` or `inconclusive` | Apache-2.0 | 0.4.3 (PyPI), 2026-11-21 |
| [MCP Rig](https://github.com/gorkemgul/mcp-rig) | The tools of MCP servers, from test cases you write | If the case asks: `verify` steps call the server's own read tools and compare with the count you expect | Response dropped, or connection closed, after the server ran the call; first attempt only | Yes: a GitHub Action, JUnit output, exit codes 0 to 2 | No: assertions pass or fail; a lint warning names tools that look unsafe to retry | MIT | 0.4.1, 2026-10-06 |
| [IdempotencyBench](https://github.com/gssanjana4/idempotencybench) | Agents and models, in a simulated tool world (also served over MCP) | Yes, in its own simulated world: a ground-truth effect ledger the agent cannot see | Time-out after or before the commit, HTTP 500 after the commit; five retry modes | No workflow; a benchmark run by hand | No | Code MIT; tasks and transcripts CC BY 4.0 | Tag v1.0.1 (not on PyPI), 2026-10-30 |
| [mcp-retry-repro](https://github.com/brianhliou/mcp-retry-repro) | Four fixed reproductions: MCP SDK clients, a retrying harness, a LangGraph graph | A ledger file its own demo tools write to | Client time-out then cancel; server killed and restarted; Streamable HTTP time-out; an error raised after the tool returned | No | No | MIT | None (one commit), 2026-09-01 |
| [MCP Inspector](https://github.com/modelcontextprotocol/inspector) | MCP servers, by hand or from a script (web, CLI, terminal clients) | No | None found | Its CLI is meant for "automation, CI" smoke tests; "not a conformance suite" | No | Moving from MIT to Apache-2.0 | 2.19.0 (npm), 2026-12-11 |
| [MCP conformance suite](https://github.com/modelcontextprotocol/conformance) | MCP servers and clients, against the specification | No | Protocol scenarios; no lost-response scenario found | Yes: a GitHub Action | No | Moving from MIT to Apache-2.0 (npm says MIT) | 0.1.16 (npm latest; 0.2.0-alpha.12 on 2026-10-01), 2026-03-30 |

Read on 2026-12-17, 2026-12-31, 2027-01-01; sources in [docs/SOURCES.md](docs/SOURCES.md).
<!-- neighbours:end -->

What the others do that oncecall does not: SafeSink checks whether a server's declared
annotations are true, MCP Rig runs any test case you write and compares tool lists with a
stored snapshot, IdempotencyBench measures how often models themselves repeat an
action, the conformance suite checks clients as well as servers against the whole
specification, the Inspector lets a person call tools by hand, and mcp-retry-repro kills
and restarts an MCP server mid-call, which `oncecall check` does not do.

## Limits the tests keep true

- Reading back is safe only if an effect lands within the configured in-flight
  bound. A test shows the duplicate when it does not.
- A service that forgets a key after a server error repeats the effect.
- A request the network delivers twice is repeated by any service that ignores
  keys.

## Web site

A static site shows the results, an explorer of the replication, a playground (a
scripted agent against the simulated services) and the method. It renders only
`web/data/site.json` and `web/data/cube.json`, which `uv run oncecall site-data`
builds from the stored results. The playground can also use an open model through
Hugging Face Inference Providers; that mode is off unless a deployment provides a
token, and it has a daily spending cap (docs/COSTS.md).

Rephrased retries: a planned similarity check for retries whose wording changed was
evaluated on the stored traces and not shipped, because every retry in them repeated
its arguments exactly ([docs/REPHRASE.md](docs/REPHRASE.md)).

```bash
docker compose up --build   # site on http://localhost:3000, API on http://localhost:8000
```

Operations (health probe, backup, restore) are in [docs/OPERATIONS.md](docs/OPERATIONS.md).

## How this was built

This project was built with an AI coding agent (Claude Code) working from a written
plan and task list that I set and reviewed. The agent wrote the code, tests and
documents; every number in this README comes from a run stored in this repository
(`audit/results/`, `bench/`) and is checked by tests.

## Licence

MIT.
