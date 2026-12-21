import Link from "next/link";
import { data } from "@/lib/data";
import decide from "@/data/decide.json";
import recorded from "@/data/recorded.json";
import type { TraceData } from "@/components/Trace";
import { FirstRound, type Round } from "@/components/DecideRound";
import { HeroStory } from "@/components/HeroStory";
import { Tabs } from "@/components/Tabs";
import { ButtonLink, Card, CodeBlock, Container, GitHubIcon, Section, Stat } from "@/components/ui";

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
  const install = "uvx oncecall-mcp demo";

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
              <ButtonLink href="/decide/" testid="start-decide">
                You are the agent
              </ButtonLink>
              <ButtonLink href="/tour/" variant="dark" testid="start-tour">
                Watch the demo
              </ButtonLink>
              <Link href="/review/#contribution" className="py-2 text-sm font-semibold text-brand-100 hover:underline">
                My contribution <span aria-hidden="true">→</span>
              </Link>
            </div>
            <div className="max-w-xl">
              <CodeBlock wrap code={install} label="Run locally with uv" />
            </div>
          </div>
        </Container>
      </div>

      <Container>
        {/* The first round of /decide/ (T216) */}
        <Section id="decide" title="You are the agent. What now?">
          <FirstRound round={decide.rounds[0] as unknown as Round} />
        </Section>

        {/* Proof */}
        <Section
          id="numbers"
          title="What happened under test?"
          lead={<>Pick a number for its evidence, or <Link href="/results/#case-studies" className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current">walk through three cases</Link> to see why a success message can hide a duplicate.</>}
        >
          <div data-testid="headline" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat
              tone="repeat"
              value={`${a["repeats, no claim"]} of ${a.cases}`}
              label="write-tool cases repeated their effect"
              detail={`${a.targets} open-source MCP servers; the reply was lost and the call sent again.`}
              href="/results/#audit"
            />
            <Stat
              tone="repeat"
              value={`${f.repeated} of ${f.cases}`}
              label="agent-framework cases repeated"
              detail="All from the retry options, none from the defaults."
              href="/results/#frameworks"
            />
            <Stat
              tone="brand"
              value={r.episodes}
              label="episodes with a real model"
              detail={`${r.adapters} agent frameworks, ${r.repeated} repeated effect.`}
              href="/results/#replication"
            />
            <Stat
              tone="once"
              value={`+${o.added_median_ms} ms`}
              label="median cost of the proxy per call"
              detail={`Over ${o.calls} calls.`}
              href="/results/#overhead"
            />
          </div>
        </Section>

        {/* How it works */}
        <Section
          id="how"
          title="How oncecall works"
          lead="A reply can be lost after the action happened. The agent cannot tell that from a call that never arrived."
        >
          <div className="grid gap-4 md:grid-cols-3">
            <Step n="1" title="Check" tone="text-link">
              <code className="code-inline">oncecall check</code> loses the answer of each write tool, retries, and counts
              the effect with a separate read.
            </Step>
            <Step n="2" title="Protect" tone="text-once">
              <code className="code-inline">oncecall proxy</code> retries with the same idempotency key, or looks up
              whether the action happened.
            </Step>
            <Step n="3" title="Hold" tone="text-held">
              If the service offers neither, nobody can know. The proxy holds the call for a person instead of guessing.
            </Step>
          </div>
          <div className="hidden sm:block"><Architecture /></div>
        </Section>

        {/* How to use it */}
        <Section id="use" title="Use it where you already work">
          <Tabs
            name="Ways to use oncecall"
            tabs={[
              {
                id: "shell",
                title: "Command line",
                body: (
                  <Use text="Finds the write tools, retries them, and counts what happened. Run it only against a test instance.">
                    <CodeBlock
                      wrap
                      code={`uvx oncecall-mcp init --url http://127.0.0.1:8000/mcp\nuvx oncecall-mcp check --url http://127.0.0.1:8000/mcp \\\n  --config oncecall.toml`}
                    />
                  </Use>
                ),
              },
              {
                id: "tests",
                title: "Your tests",
                body: (
                  <Use text="The same check as one assertion.">
                    <CodeBlock
                      wrap
                      label="python"
                      code={`from oncecall.testing import assert_retry_safe\n\ndef test_pay_invoice_is_retry_safe():\n    assert_retry_safe(my_mcp_server, "oncecall.toml")`}
                    />
                  </Use>
                ),
              },
              {
                id: "ci",
                title: "GitHub Actions",
                body: (
                  <Use text="Fails the build when a tool repeats its effect.">
                    <CodeBlock
                      wrap
                      label="GitHub Actions"
                      code={`- uses: JASHD12/oncecall@v0.1.0\n  with:\n    stdio: python -m my_mcp_server\n    config: oncecall.toml`}
                    />
                  </Use>
                ),
              },
            ]}
          />
        </Section>

        {/* Rigour */}
        <Section id="rigour" title="How the results were checked">
          <Card className="space-y-5">
            <ul className="grid gap-4 text-sm leading-relaxed text-body md:grid-cols-3">
              <Check>
                <b>Planned first.</b>{" "}
                <a className="text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={file("bench/PREREGISTRATION.md")}>
                  The plan
                </a>{" "}
                and the scoring rule were committed before any paid run.
              </Check>
              <Check>
                <b>Counted by the service.</b> The agent never sees that record, and a seed decides every simulated run.
              </Check>
              <Check>
                <b>Repeatable.</b> <code className="code-inline">oncecall reproduce</code> runs published cases again on
                your computer.
              </Check>
            </ul>
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-5">
              <ButtonLink href="/review/">Engineering tour</ButtonLink>
              <ButtonLink href="/method/" variant="secondary">
                Method & limits
              </ButtonLink>
              <p className="text-sm text-muted sm:ml-auto">
                Built by{" "}
                <a className="inline-flex items-center gap-1.5 align-bottom font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={data.project.builder.url}>
                  <GitHubIcon /> {data.project.builder.name}
                </a>
              </p>
            </div>
          </Card>
        </Section>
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
      <p className="mt-2 text-sm leading-relaxed text-muted">{children}</p>
    </Card>
  );
}

function Use({ text, children }: { text: string; children: React.ReactNode }) {
  return (
    <div className="space-y-3 p-4 sm:p-5">
      <p className="text-sm text-muted">{text}</p>
      {children}
    </div>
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
    <span aria-hidden="true" className="text-center text-muted">
      <span className="sm:hidden">↓</span>
      <span className="hidden sm:inline">→</span>
    </span>
  );
  return (
    <Card>
      <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className={`${box} border-line-strong bg-subtle text-heading`}>AI agent</div>
        {arrow}
        <div className={`${box} border-accent-line bg-accent-soft text-link`}>
          oncecall proxy
          <span className="block text-xs font-normal text-link">claim · write-ahead · send · settle</span>
        </div>
        {arrow}
        <div className={`${box} border-line-strong bg-subtle text-heading`}>MCP server</div>
        {arrow}
        <div className={`${box} border-line-strong bg-subtle text-heading`}>Payment, order or e-mail service</div>
      </div>
      <p className="mt-3 text-center text-xs text-muted sm:text-left">
        Under the proxy: a store with an atomic claim (SQLite or Postgres) and a hash-chained decision log.
      </p>
    </Card>
  );
}
