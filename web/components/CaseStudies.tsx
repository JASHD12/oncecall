"use client";

import Link from "next/link";
import { useState } from "react";
import type { Site } from "@/lib/data";
import { Tabs } from "@/components/Tabs";

type Run = {
  id: string;
  effects: number;
  agent_saw: string[];
  ground_truth: { seq: number; reference: string; step: number }[];
};

type Studies = {
  without: Run;
  protectedRun: Run;
  replication: Site["replication"];
  cases: Site["cases"];
  repository: string;
};

const heading = "text-xl font-bold tracking-tight text-heading sm:text-2xl";
const link = "inline-flex items-center gap-1 text-sm font-semibold text-link hover:underline";
const grid = "grid min-w-0 items-center gap-5 p-4 sm:p-6 lg:grid-cols-[1.15fr_1fr] lg:gap-9";
const text = "min-w-0 space-y-3 text-sm leading-relaxed text-body sm:text-base";
const label = "text-xs font-bold uppercase tracking-wider";

function Payment({ without, protectedRun }: Pick<Studies, "without" | "protectedRun">) {
  const [protectedMode, setProtectedMode] = useState(false);
  const run = protectedMode ? protectedRun : without;
  return (
    <div className={grid}>
      <div className={text}>
        <p className={`${label} text-link`}>Recorded simulation</p>
        <h3 className={heading}>{protectedMode
          ? "The bank recognized the retry."
          : "The agent saw success. The bank paid twice."}</h3>
        <p>
          The simulated bank paid the invoice, but the reply never arrived. Without protection, the agent
          retried the payment and received a success message. Only the bank’s ledger revealed the duplicate.
        </p>
        <p>With oncecall, the retry uses the same key. This bank recognizes the key and returns the original result.</p>
        <Link className={link} href={`/trace/?id=${run.id}`}>Inspect this payment trace →</Link>
      </div>
      <div className="min-w-0 rounded-xl bg-ink p-4 text-white sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className={`${label} text-slate-300`}>Simulated bank</span>
          <button type="button" aria-pressed={protectedMode}
            className="flex min-h-10 items-center gap-2 rounded-lg border border-white/25 px-3 text-sm font-semibold hover:bg-white/10"
            onClick={() => setProtectedMode(!protectedMode)}>
            <span aria-hidden="true" className={`flex h-5 w-9 items-center rounded-full p-1 ${protectedMode ? "justify-end bg-emerald-500" : "bg-slate-500"}`}>
              <span className="size-3 rounded-full bg-white" />
            </span>
            <span>Use oncecall<span aria-hidden="true">: {protectedMode ? "on" : "off"}</span></span>
          </button>
        </div>
        <div aria-live="polite" aria-atomic="true" data-testid="case-payment">
          <dl className="my-4 grid grid-cols-2 divide-x divide-white/20">
            <div className="pr-3">
              <dt className="text-sm text-slate-300">Final reply</dt>
              <dd className="mt-1 break-words font-mono text-lg font-bold text-emerald-300 sm:text-2xl">{run.agent_saw.at(-1)}</dd>
            </div>
            <div className="pl-4">
              <dt className="text-sm text-slate-300">Payments</dt>
              <dd className={`mt-1 text-lg font-bold tabular-nums sm:text-2xl ${run.effects > 1 ? "text-red-300" : "text-emerald-300"}`}>{run.effects}</dd>
            </div>
          </dl>
          <ul key={run.id} className="rise space-y-2" aria-label="Payment ledger">
            {run.ground_truth.map((entry) => (
              <li key={entry.seq} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/10 px-3 py-2 text-sm">
                <code className="break-all">{entry.reference}</code>
                <span>Paid · step {entry.step}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function Replication({ replication: run, cases, repository }: Pick<Studies, "replication" | "cases" | "repository">) {
  return (
    <div className={grid}>
      <div className={text}>
        <p className={`${label} text-link`}>Pre-registered · IdempotencyBench</p>
        <h3 className={heading}>Why did the model rarely repeat an action?</h3>
        <p>
          Claude Haiku 5.5 could check what had already happened. When the service ignored keys,
          the model checked <code className="code-inline">list_effects</code> after a timeout or error
          in <strong>{cases.checked} of {cases.ambiguous}</strong> episodes.
        </p>
        <p>
          In the exception, LangGraph received an error after the service sent an email. The model
          sent it again. The benchmark still marked the task successful.
        </p>
        <p>With so few repeats, this run cannot establish whether the proxy helps.</p>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          <Link className={link} href="/explore/?repeated=yes&success=yes">Find the repeated email →</Link>
          <a className={link} href={`${repository}/blob/main/docs/REPLICATION.md`}>Replication report ↗</a>
        </div>
      </div>
      <div className="min-w-0 rounded-xl bg-accent-soft p-4 sm:p-5">
        <h4 className={`${label} text-link`}>Real model · simulated services</h4>
        <dl data-testid="case-replication" className="mt-3 divide-y divide-accent-line text-sm text-body">
          {[
            ["Repeated effect", run.repeated, run.scored],
            ["Repeated without protection", run.repeated_without_protection, run.without_protection],
            ["Benchmark successes", cases.successes, run.scored],
          ].map(([title, count, total]) => (
            <div key={title} className="flex flex-wrap items-center justify-between gap-1 py-2">
              <dt>{title}</dt>
              <dd className="font-bold tabular-nums text-heading">{count} of {total}</dd>
            </div>
          ))}
        </dl>
        <details className="group mt-3 rounded-lg bg-card p-3 text-sm">
          <summary className="flex cursor-pointer items-center justify-between gap-2 font-semibold text-heading">
            Why did payment tasks fail?
            <span aria-hidden="true" className="text-link group-open:rotate-180">⌄</span>
          </summary>
          <p className="mt-2 leading-relaxed text-body">
            In {cases.payment_misses} of {cases.payments} payment tasks, the payment happened once but the
            memo failed the exact text check. The model added “Payment for” before the invoice ID.
          </p>
        </details>
      </div>
    </div>
  );
}

function Matching({ cases, repository }: Pick<Studies, "cases" | "repository">) {
  return (
    <div className={grid}>
      <div className={text}>
        <p className={`${label} text-held`}>Exploratory study · Feature declined</p>
        <h3 className={heading}>Should similar wording stop a retry?</h3>
        <p>
          A model might rephrase a request when retrying it. In this run,
          <strong> {cases.identical} of {cases.retries} retries</strong> used exactly the same arguments.
          There were no rephrased retries to test.
        </p>
        <p>
          Word overlap would have paused legitimate requests. Fuzzy matching stayed out of the proxy.
        </p>
        <a className={link} href={`${repository}/blob/main/docs/REPHRASE.md`}>Read the experiment and decision ↗</a>
      </div>
      <div className="rounded-xl border border-held-line bg-held-soft p-4 sm:p-5">
        <h4 className={`${label} text-held`}>Incorrect holds on distinct test calls</h4>
        <dl data-testid="case-matching" className="mt-4 grid grid-cols-2 gap-3">
          {([["Exact arguments", cases.exact_holds], ["Fields + word overlap", cases.false_holds]] as const).map(([method, count]) => (
            <div key={method} className="flex min-w-0 flex-col gap-3 rounded-lg bg-card p-3">
              <dt className="flex-1 text-sm font-medium text-body">{method}</dt>
              <dd className="flex flex-wrap items-baseline gap-x-1 text-sm tabular-nums text-muted">
                <strong className={`text-3xl ${count ? "text-held" : "text-heading"}`}>{count}</strong> of {cases.distinct}
              </dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-sm leading-relaxed text-held">
          The test paired different tasks that could share a payee, calendar or much of a title.
        </p>
      </div>
    </div>
  );
}

/** Server-supplied evidence keeps the complete run archive out of this client component. */
export function CaseStudies(studies: Studies) {
  return (
    <section id="case-studies" aria-labelledby="case-heading" className="scroll-mt-32 py-5 sm:py-8">
      <h2 id="case-heading" className="mb-4 text-2xl font-bold tracking-tight text-heading">Case studies</h2>
      <Tabs
        name="Case studies"
        tabs={[
          { id: "payment", title: "Payment", body: <Payment {...studies} /> },
          { id: "replication", title: "Replication", body: <Replication {...studies} /> },
          { id: "matching", title: "Retry matching", body: <Matching {...studies} /> },
        ]}
      />
    </section>
  );
}
