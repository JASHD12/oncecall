import Link from "next/link";
import { data } from "@/lib/data";
import recorded from "@/data/recorded.json";
import type { TraceData } from "@/components/Trace";
import { HeroStory } from "@/components/HeroStory";
import { ButtonLink, Card, CodeBlock, Container, Section, Stat } from "@/components/ui";

// The landing page (T196). Every number is from site.json; the animated runs are the
// recorded runs of the tour's first two steps (recorded.json, built by `oncecall site-data`).
const runs = recorded.runs as unknown as Record<string, TraceData>;
const WITHOUT = runs["pay_invoice|lost_response|keys|none"];
const WITH = runs["pay_invoice|lost_response|keys|oncecall"];

const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

export default function Home() {
  const a = data.audit.summary;
  const f = data.frameworks;
  const r = data.replication;
  const o = data.overhead;
  const install = `uvx --from git+${repo} oncecall demo`;

  return (
    <>
      {/* Hero */}
      <div className="relative overflow-hidden bg-ink text-white">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(60rem_30rem_at_10%_-10%,rgba(99,102,241,0.35),transparent),radial-gradient(40rem_20rem_at_90%_10%,rgba(220,38,38,0.18),transparent)]" />
        <Container className="relative grid items-center gap-x-10 gap-y-5 py-7 sm:py-12 lg:grid-cols-[1fr_1.12fr] lg:py-16">
          <div className="min-w-0 space-y-4 lg:self-end">
            <p className="text-xs font-semibold uppercase tracking-widest text-brand-200">
              AI agent reliability · MCP
            </p>
            <h1 className="text-[clamp(1.75rem,7.6vw,3rem)] font-bold leading-[1.1] tracking-tight">
              Your agent retried.<br />
              <span className="text-red-300">Did you pay twice?</span>
            </h1>
            <p className="max-w-lg leading-relaxed text-slate-300 sm:text-lg">
              The bank sent the payment but its reply never arrived. See how a stable idempotency key lets the bank recognise a retry.
            </p>
          </div>
          <div className="min-w-0 lg:col-start-2 lg:row-start-1 lg:row-span-2">
            <HeroStory without={WITHOUT} withOncecall={WITH} />
          </div>
          <div className="min-w-0 space-y-5 lg:self-start">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
              <ButtonLink href="/tour/" testid="start-tour">
                Watch the demo
              </ButtonLink>
              <Link href="/review/#contribution" className="py-2 text-sm font-semibold text-brand-100 hover:underline">
                My contribution <span aria-hidden="true">→</span>
              </Link>
            </div>
            <div className="max-w-xl">
              <CodeBlock wrap code={install} label="Run locally with uv and Git" />
            </div>
          </div>
        </Container>
      </div>

      <Container>
        {/* Proof */}
        <Section
          id="numbers"
          title="What happened under test?"
          lead={<>Explore the measurements below or <Link href="/results/#case-studies" className="font-semibold text-brand-700 hover:underline">walk through three cases</Link> to see why a success message can hide a duplicate.</>}
        >
          <div data-testid="headline" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat
              tone="repeat"
              value={`${a["repeats, no claim"]} of ${a.cases}`}
              label="write-tool cases repeated their effect"
              detail={`Audit of ${a.targets} open-source MCP servers: lose the response, retry once, count what really happened.`}
              href="/results/#audit"
            />
            <Stat
              tone="repeat"
              value={`${f.repeated} of ${f.cases}`}
              label="agent-framework cases repeated"
              detail="Popular agent frameworks under injected faults; the repeats came from their retry options."
              href="/results/#frameworks"
            />
            <Stat
              tone="brand"
              value={r.episodes}
              label="episodes with a real model"
              detail={`IdempotencyBench through ${r.adapters} agent frameworks, pre-registered: ${r.repeated} repeated effect. Cost ${r.usd} USD.`}
              href="/results/#replication"
            />
            <Stat
              tone="once"
              value={`+${o.added_median_ms} ms`}
              label="median cost of the proxy per call"
              detail={`Over ${o.calls} calls. A replayed call answers in ${o.proxied_replay_median_ms} ms.`}
              href="/results/#overhead"
            />
          </div>
        </Section>

        {/* How it works */}
        <Section
          id="how"
          title="How oncecall works"
          lead="The answer to a tool call can be lost after the action happened. No client can tell that from a call that never arrived, unless the service helps. oncecall uses what the service offers, and never guesses."
        >
          <div className="grid gap-4 md:grid-cols-3">
            <Step n="1" title="Check" tone="text-brand-600">
              <code className="code-inline">oncecall check</code> calls each write tool of an MCP server, breaks the
              answer (lost, timed out, error after commit), retries, and counts the effect with a separate read.
            </Step>
            <Step n="2" title="Protect" tone="text-once">
              The <code className="code-inline">oncecall proxy</code> sits between agent and server. It sends a retry
              with the same idempotency key, or reads back whether the action happened before repeating it.
            </Step>
            <Step n="3" title="Hold" tone="text-held">
              If the service offers neither a key nor a read-back, nobody can know. oncecall holds the call for a
              person instead of guessing, and logs every decision in a hash-chained log.
            </Step>
          </div>
          <Architecture />
        </Section>

        {/* Where to use it */}
        <Section id="use" title="Use it where you already work" lead="A command, a test helper and a GitHub Action, all from one package.">
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="min-w-0 space-y-2">
              <p className="font-semibold text-ink">From the command line</p>
              <CodeBlock
                wrap
                code={`oncecall init --url http://127.0.0.1:8000/mcp\noncecall check --url http://127.0.0.1:8000/mcp \\\n  --config oncecall.toml`}
              />
            </div>
            <div className="min-w-0 space-y-2">
              <p className="font-semibold text-ink">In your tests</p>
              <CodeBlock
                wrap
                label="python"
                code={`from oncecall.testing import assert_retry_safe\n\ndef test_pay_invoice_is_retry_safe():\n    assert_retry_safe(my_mcp_server, "oncecall.toml")`}
              />
            </div>
            <div className="min-w-0 space-y-2">
              <p className="font-semibold text-ink">In CI</p>
              <CodeBlock
                label="GitHub Actions"
                code={`- uses: JASHD12/oncecall@main\n  with:\n    stdio: python -m my_mcp_server\n    config: oncecall.toml`}
              />
            </div>
          </div>
          <p className="text-sm text-slate-600">
            Run <code className="code-inline">check</code> only against test instances: it really calls the write tools.
            Full instructions are in the{" "}
            <a className="font-semibold text-brand-600 hover:underline" href={repo}>
              README
            </a>
            .
          </p>
        </Section>

        {/* Audience */}
        <Section id="who" title="Who it is for">
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <p className="font-semibold text-ink">Teams building AI agents</p>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                Find out whether your framework&apos;s retry settings can repeat a payment, an order or an e-mail
                before your customers do.
              </p>
            </Card>
            <Card>
              <p className="font-semibold text-ink">MCP server authors</p>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                Check that your write tools are safe to retry, and fix them with the{" "}
                <Link className="font-semibold text-brand-600 hover:underline" href="/guide/">
                  field guide
                </Link>
                : each pattern has a failing and a fixed server.
              </p>
            </Card>
            <Card>
              <p className="font-semibold text-ink">Platform and reliability engineers</p>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                Put a proxy with a write-ahead store and a decision log in front of agent tools, and see what it costs per
                call.
              </p>
            </Card>
          </div>
        </Section>

        {/* Rigour */}
        <Section id="rigour" title="How the results were checked">
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <ul className="space-y-3 text-sm leading-relaxed text-slate-700">
                <Check>
                  <b>Pre-registered.</b> The real-model replication&apos;s plan, cost estimate and scoring rule were committed
                  before any paid run (
                  <a className="text-brand-600 hover:underline" href={file("bench/PREREGISTRATION.md")}>
                    the plan
                  </a>
                  ).
                </Check>
                <Check>
                  <b>Deterministic.</b> The simulated services keep a ground-truth record the agent cannot see; every run is
                  decided by its seed.
                </Check>
                <Check>
                  <b>Reproducible.</b> Every finding has a one-command reproduction, and{" "}
                  <code className="code-inline">oncecall reproduce</code> reruns published cases from the installed package.
                </Check>
                <Check>
                  <b>Responsible.</b> Findings go to maintainers first; library names stay hidden until they have had time to
                  respond.
                </Check>
                <Check>
                  <b>Tested.</b> Unit, property and simulation tests, and {data.project.ci_jobs.length} CI jobs on every
                  push.
                </Check>
              </ul>
            </Card>
            <Card className="flex flex-col gap-5 bg-gradient-to-br from-brand-50 to-white">
              <div className="space-y-2">
                <p className="text-lg font-semibold text-ink">Reviewing the engineering?</p>
                <p className="text-sm leading-relaxed text-slate-600">
                  A guided path through the design, the protocol state machine, the stores, the simulator, the statistics
                  and the CI, for a 2, 10 or 30 minute read.
                </p>
              </div>
              <div className="flex flex-wrap gap-3">
                <ButtonLink href="/review/">Engineering tour</ButtonLink>
                <ButtonLink href="/method/" variant="secondary">
                  Method & limits
                </ButtonLink>
              </div>
            </Card>
          </div>
        </Section>

        {/* Closing call to action */}
        <section className="my-8 overflow-hidden rounded-3xl bg-ink px-6 py-10 text-center text-white sm:px-12">
          <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">See a payment go out twice, then once.</h2>
          <p className="mx-auto mt-3 max-w-xl text-slate-300">
            The demo runs in your browser in a minute. The playground lets you pick the failure and the protection.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <ButtonLink href="/tour/">Watch the demo</ButtonLink>
            <ButtonLink href="/playground/" variant="dark">
              Open the playground
            </ButtonLink>
          </div>
        </section>
      </Container>
    </>
  );
}

function Step({ n, title, tone, children }: { n: string; title: string; tone: string; children: React.ReactNode }) {
  return (
    <Card>
      <p className={`text-sm font-bold ${tone}`}>
        {n} · {title}
      </p>
      <p className="mt-2 text-sm leading-relaxed text-slate-600">{children}</p>
    </Card>
  );
}

function Check({ children }: { children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span aria-hidden="true" className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-once-soft text-xs font-bold text-once">
        ✓
      </span>
      <span>{children}</span>
    </li>
  );
}

/** The request path, drawn: agent, proxy, MCP server, service; the store and log under the proxy. */
function Architecture() {
  const box = "rounded-xl border px-3 py-2 text-center text-sm font-semibold";
  const arrow = (
    <span aria-hidden="true" className="text-center text-slate-400">
      <span className="sm:hidden">↓</span>
      <span className="hidden sm:inline">→</span>
    </span>
  );
  return (
    <Card>
      <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className={`${box} border-slate-300 bg-slate-50 text-ink`}>AI agent</div>
        {arrow}
        <div className={`${box} border-brand-200 bg-brand-50 text-brand-700`}>
          oncecall proxy
          <span className="block text-xs font-normal text-brand-600">claim · write-ahead · send · settle</span>
        </div>
        {arrow}
        <div className={`${box} border-slate-300 bg-slate-50 text-ink`}>MCP server</div>
        {arrow}
        <div className={`${box} border-slate-300 bg-slate-50 text-ink`}>Payment, order or e-mail service</div>
      </div>
      <p className="mt-3 text-center text-xs text-slate-500 sm:text-left">
        Under the proxy: a store with an atomic claim (SQLite or Postgres) and a hash-chained decision log.
      </p>
    </Card>
  );
}
