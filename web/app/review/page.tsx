import Link from "next/link";
import { data } from "@/lib/data";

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
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">For reviewers</h1>
      <p>
        oncecall asks one question: when an AI agent&apos;s tool call fails and is retried, does the action
        happen twice? It measures this on simulated services and real agent frameworks, and offers a small layer
        that keeps such calls to one effect where the service makes that possible.
      </p>

      <section className="space-y-2">
        <h2 className="text-xl font-semibold">If you have 2, 10 or 30 minutes</h2>
        <ol className="list-decimal space-y-1 pl-6">
          <li>
            <b>2 minutes:</b> <Link className="underline" href="/tour/">run the 60-second demo</Link>: the same lost
            answer gives two payments, then one with oncecall, then a held call when the service offers no way to check.
          </li>
          <li>
            <b>10 minutes:</b> <Link className="underline" href="/results/">the results</Link> (an audit of{" "}
            {data.audit.summary.targets} MCP servers, {data.frameworks.cases} agent-framework cases, and{" "}
            {r.episodes} episodes of IdempotencyBench with a real model), then{" "}
            <Link className="underline" href="/method/">the method and its limits</Link>.
          </li>
          <li>
            <b>30 minutes:</b> read <a className="underline" href={file("docs/DESIGN.md")}>the design</a>, then pick one
            section below and follow it into the code.
          </li>
        </ol>
      </section>

      <section className="space-y-2">
        <h2 className="text-xl font-semibold">How it fits together</h2>
        <pre data-testid="architecture" className="overflow-x-auto rounded bg-slate-100 p-3 text-xs">{`agent ──► oncecall proxy ──► MCP server ──► service
              │  claim, write-ahead "sent", send, settle
              ▼
            store (SQLite / Postgres)   decision log (hash-chained)

checker: calls each write tool, loses the answer, retries, counts effects with a probe
world:   simulated services whose ground-truth record the agent cannot see`}</pre>
      </section>

      {SECTIONS.map((s) => (
        <section key={s.title} className="space-y-2">
          <h2 className="text-xl font-semibold">{s.title}</h2>
          <ul className="list-disc pl-6">
            {s.items.map((i) => (
              <li key={i.path}>
                <a className="underline" href={file(i.path)}>
                  {i.text}
                </a>
              </li>
            ))}
          </ul>
        </section>
      ))}

      <section className="space-y-2">
        <h2 className="text-xl font-semibold">Checks</h2>
        <p data-testid="checks">
          The unit, property and simulation tests run in <code>make check</code> with no network. CI runs{" "}
          {data.project.ci_jobs.length} jobs on every push: {data.project.ci_jobs.join(", ")}.
        </p>
      </section>
    </div>
  );
}
