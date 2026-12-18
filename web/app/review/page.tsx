import type { Metadata } from "next";
import Link from "next/link";
import { data } from "@/lib/data";
import { Card, Container, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = {
  title: "Engineering tour",
  description: "A guided read of oncecall for engineers and reviewers: the protocol, the stores, the simulator, the agent-framework study, the statistics and the CI.",
};

// A guide for a reviewer (for example someone hiring for software, AI, ML or data roles).
// Every number comes from site.json; every file link points into the repository.
const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

const SECTIONS: { title: string; items: { text: string; path: string }[] }[] = [
  {
    title: "Systems and reliability",
    items: [
      { text: "The protocol: claim, write-ahead, send, settle; reconcile by key, read-back or hold", path: "docs/DESIGN.md" },
      { text: "The core state machine, with no I/O", path: "src/oncecall/core/protocol.py" },
      { text: "Stores with an atomic claim (SQLite and Postgres)", path: "src/oncecall/core/store.py" },
      { text: "Deterministic simulator and its invariants", path: "src/oncecall/sim" },
      { text: "The MCP proxy, observe and enforce modes", path: "src/oncecall/proxy" },
    ],
  },
  {
    title: "AI agents and ML",
    items: [
      { text: "Which layer retries: agent frameworks under injected faults", path: "docs/FRAMEWORKS.md" },
      { text: "Replication on IdempotencyBench with a real model, pre-registered", path: "bench/PREREGISTRATION.md" },
      { text: "The results, with every failed and rerun episode listed", path: "docs/REPLICATION.md" },
      { text: "Adapters: a plain loop, LangGraph, the OpenAI Agents SDK", path: "bench/adapters" },
    ],
  },
  {
    title: "Data and statistics",
    items: [
      { text: "Wilson intervals and the exact McNemar test", path: "src/oncecall/bench/stats.py" },
      { text: "Every number on this site is computed from stored results", path: "src/oncecall/site.py" },
      { text: "Exploratory analyses, labelled as such", path: "src/oncecall/bench/explore.py" },
      { text: "Costs estimated before each paid run, then measured", path: "docs/COSTS.md" },
    ],
  },
  {
    title: "Engineering practice",
    items: [
      { text: "Decisions with context and the alternatives rejected", path: "docs/DECISIONS.md" },
      { text: "Operations: health check, runbook, restore", path: "docs/OPERATIONS.md" },
      { text: "Bugs found in this project's own code, and how", path: "docs/BUGS_FOUND.md" },
      { text: "Related work, and what this project does not claim", path: "docs/RELATED_WORK.md" },
      { text: "CI workflows", path: ".github/workflows/ci.yml" },
    ],
  },
];

export default function Review() {
  const r = data.replication;
  return (
    <Container>
      <PageHeader
        eyebrow="Engineering tour"
        title="How oncecall is built"
        lead={
          <p>
            oncecall asks one question: when an AI agent&apos;s tool call fails and is retried, does the action happen
            twice? It measures this on simulated services and real agent frameworks, and offers a small layer that keeps
            such calls to one effect where the service makes that possible. This page is a path through the work for an
            engineer or a reviewer.
          </p>
        }
      />

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <p className="text-sm font-bold text-brand-600">2 minutes</p>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            <Link className="font-semibold text-ink hover:underline" href="/tour/">
              Run the 60-second demo
            </Link>
            : the same lost answer gives two payments, then one with oncecall, then a held call when the service offers no
            way to check.
          </p>
        </Card>
        <Card>
          <p className="text-sm font-bold text-brand-600">10 minutes</p>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            <Link className="font-semibold text-ink hover:underline" href="/results/">
              The results
            </Link>{" "}
            (an audit of {data.audit.summary.targets} MCP servers, {data.frameworks.cases} agent-framework cases, and {r.episodes}{" "}
            episodes of IdempotencyBench with a real model), then{" "}
            <Link className="font-semibold text-ink hover:underline" href="/method/">
              the method and its limits
            </Link>
            .
          </p>
        </Card>
        <Card>
          <p className="text-sm font-bold text-brand-600">30 minutes</p>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Read{" "}
            <a className="font-semibold text-ink hover:underline" href={file("docs/DESIGN.md")}>
              the design
            </a>
            , then pick one area below and follow it into the code.
          </p>
        </Card>
      </div>

      <Section title="How it fits together">
        <div className="overflow-x-auto rounded-2xl bg-ink shadow-sm">
          <pre data-testid="architecture" className="p-5 font-mono text-xs leading-relaxed text-slate-200 sm:text-sm">{`agent ──► oncecall proxy ──► MCP server ──► service
              │  claim, write-ahead "sent", send, settle
              ▼
            store (SQLite / Postgres)   decision log (hash-chained)

checker: calls each write tool, loses the answer, retries, counts effects with a probe
world:   simulated services whose ground-truth record the agent cannot see`}</pre>
        </div>
      </Section>

      <div className="grid gap-4 md:grid-cols-2">
        {SECTIONS.map((s) => (
          <Card key={s.title}>
            <h2 className="text-lg font-bold text-ink">{s.title}</h2>
            <ul className="mt-3 space-y-2">
              {s.items.map((i) => (
                <li key={i.path}>
                  <a className="group block rounded-lg p-2 -mx-2 hover:bg-slate-50" href={file(i.path)}>
                    <span className="block text-sm text-slate-700 group-hover:text-brand-700">{i.text}</span>
                    <span className="block font-mono text-xs text-slate-400">{i.path}</span>
                  </a>
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>

      <Section title="Checks">
        <p data-testid="checks" className="max-w-3xl leading-relaxed text-slate-700">
          The unit, property and simulation tests run in <code className="code-inline">make check</code> with no network. CI
          runs {data.project.ci_jobs.length} jobs on every push: {data.project.ci_jobs.join(", ")}.
        </p>
      </Section>
    </Container>
  );
}
