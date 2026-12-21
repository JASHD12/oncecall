import type { Metadata } from "next";
import Link from "next/link";
import { Architecture } from "@/components/Architecture";
import { Card, Container, PageHeader, Section } from "@/components/ui";
import cube from "@/data/cube.json";
import { data } from "@/lib/data";

export const metadata: Metadata = {
  title: "Engineering tour",
  description: "Follow a payment through oncecall, inspect the retry decisions and check the evidence from the framework study, model evaluation and proxy benchmark.",
};

const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;
const { frameworks, replication, overhead } = data;
// The explorer builds this cell from the stored replication. Only format the interval here.
const unprotected = cube.cells["*|*|*|*|none|*"];
const percent = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 2 });
const paths = [
  {
    id: "ai",
    role: "AI engineering",
    question: "Which layer retried the payment?",
    result: `${frameworks.repeated} of ${frameworks.cases} cases`,
    caption: "repeated a simulated payment in the framework study",
    decision: "Script the model to request one payment and stop. A second request after the injected fault can then be traced to the framework or protocol client.",
    limit: "The service had no idempotency keys. The script excludes retries initiated by the model itself.",
    demo: "/trace/?id=rec-pay_invoice-lost_response-keys-none",
    action: "Trace a simulated duplicate",
    source: file("src/oncecall/frameworks.py"),
    test: file("tests/test_frameworks.py"),
    report: file("docs/FRAMEWORKS.md"),
  },
  {
    id: "ml",
    role: "Machine learning",
    question: "Can a successful task still repeat?",
    result: `${replication.repeated} in ${replication.scored} episodes`,
    caption: "had a repeated effect in the real-model evaluation",
    decision: "Score task success and repeated effects separately. In the repeated episode the model sent an email again after the server returned an error. The benchmark still marked the task successful.",
    limit: `The run used ${replication.models.join(", ")} across ${replication.adapters} adapters. A different model or a tool without read-back could behave differently.`,
    demo: "/explore/?repeated=yes&success=yes",
    action: "Inspect the repeated episode",
    source: file("src/oncecall/bench/runner.py"),
    test: file("tests/test_replication.py"),
    report: file("bench/PREREGISTRATION.md"),
  },
  {
    id: "data",
    role: "Data science",
    question: "How uncertain is the baseline?",
    result: `${unprotected.repeated} of ${unprotected.n} episodes`,
    caption: `repeated without protection · 95% Wilson interval ${percent.format(unprotected.low)}–${percent.format(unprotected.high)}`,
    decision: "Report the interval alongside the observed rate. Compare protections on matched episodes with an exact McNemar test so the same task and fault appear on both sides.",
    limit: "So few episodes differed that these comparisons cannot establish a benefit from the proxy.",
    demo: "/explore/?protection=none&compare=1&b_protection=proxy",
    action: "Compare the baseline and proxy",
    source: file("src/oncecall/bench/stats.py"),
    test: file("tests/test_bench.py"),
    report: file("docs/REPLICATION.md"),
  },
  {
    id: "backend",
    role: "Backend engineering",
    question: "What does the proxy cost?",
    result: `+${overhead.added_median_ms} ms`,
    caption: `difference in median latency for a new operation · ${overhead.calls} calls per path`,
    decision: "Record the intent to send before contacting the service. After a crash, an uncertain write can be held for review. Time new operations and stored replays separately.",
    limit: "This benchmark used sequential calls on one machine with a simulated service. Concurrent traffic and network delays could change the result.",
    demo: "/trace/?id=rec-pay_invoice-lost_response-neither-oncecall",
    action: "Trace a held write",
    source: file("src/oncecall/overhead.py"),
    test: file("tests/test_overhead.py"),
    report: file(data.sources.overhead),
  },
];

const reading = [
  { text: "Protocol design", path: "docs/DESIGN.md" },
  { text: "State transitions", path: "src/oncecall/core/protocol.py" },
  { text: "Simulation tests", path: "tests/test_sim.py" },
  { text: "Model adapters", path: "tests/test_upstream_adapters.py" },
  { text: "Exploratory analysis", path: "src/oncecall/bench/explore.py" },
  { text: "Site data generation", path: "src/oncecall/site.py" },
  { text: "Experiment costs", path: "docs/COSTS.md" },
  { text: "Design decisions", path: "docs/DECISIONS.md" },
  { text: "Operations and recovery", path: "docs/OPERATIONS.md" },
  { text: "Bugs found", path: "docs/BUGS_FOUND.md" },
  { text: "Related work", path: "docs/RELATED_WORK.md" },
  { text: "CI workflow", path: ".github/workflows/ci.yml" },
];

export default function Review() {
  return (
    <Container>
      <PageHeader
        eyebrow="Engineering tour"
        title="How oncecall is built"
        lead={
          <p>
            A payment goes through, but the reply never arrives. Follow the retry from the agent to the service,
            then inspect the evidence behind each decision.
          </p>
        }
      />

      <nav aria-label="Choose a tour length" className="grid gap-2 md:grid-cols-3 md:gap-4">
        {[
          { time: "2 minutes", href: "/tour/", title: "Watch a payment retry", text: "See the same failure produce a duplicate, a single payment or a hold." },
          { time: "10 minutes", href: "#architecture", title: "Follow the request", text: "Select a component to see how it handles uncertainty and where it is tested." },
          { time: "30 minutes", href: "#paths", title: "Check the evidence", text: "Choose an engineering question, inspect a run and read the code behind it." },
        ].map((tour) => (
          <Link key={tour.href} href={tour.href}
            className="group rounded-2xl border border-line bg-card px-4 py-3 shadow-sm transition hover:border-accent hover:shadow-md md:p-5">
            <span className="text-sm font-bold text-link">{tour.time}</span>
            <span className="mt-1 block font-bold text-heading group-hover:text-link">{tour.title} <span aria-hidden="true">→</span></span>
            <span className="mt-2 hidden text-sm leading-relaxed text-muted md:block">{tour.text}</span>
          </Link>
        ))}
      </nav>

      <Section id="architecture" title="How it fits together"
        lead="Select a component to inspect its role in the simulated payment, its implementation and its tests.">
        <Architecture repository={repo} />
      </Section>

      <aside id="contribution" aria-label="Contribution" className="scroll-mt-24 rounded-2xl bg-ink p-5 text-sm leading-relaxed text-slate-200 sm:p-7">
        <h2 className="text-xl font-bold text-white">Project contribution</h2>
        <p className="mt-1 max-w-3xl">
          Jashdeep Singh set and reviewed the written plan and task list. Coding agents wrote the code, tests and documents.{" "}
          <a className="font-semibold text-brand-200 hover:underline" href={`${file("README.md")}#how-this-was-built`}>See the README</a>.
        </p>
        <nav className="mt-4 flex flex-wrap gap-2" aria-label="Evidence by role">
          {paths.map(path => <a key={path.id} className="rounded-lg bg-white/10 px-3 py-2 font-semibold text-white hover:bg-white/20" href={`#${path.id}`}>{path.role} ↓</a>)}
        </nav>
      </aside>

      <Section id="paths" title="Four ways to inspect the evidence"
        lead={<>Each path pairs a design decision with a measured result and its limits. See the <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/results/">full results</Link> or review the <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/method/">method</Link>.</>}>
        <div className="grid gap-4 lg:grid-cols-2 lg:gap-5">
          {paths.map((path) => (
            <article id={path.id} key={path.id} data-testid={`path-${path.id}`} className="min-w-0 scroll-mt-24">
              <Card className="flex h-full flex-col gap-3">
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider text-link">{path.role}</p>
                  <h3 className="mt-1 text-xl font-bold tracking-tight text-heading">{path.question}</h3>
                </div>
                <div className="rounded-xl bg-accent-soft px-4 py-3">
                  <p className="text-2xl font-bold tracking-tight text-link">{path.result}</p>
                  <p className="mt-1 text-sm leading-relaxed text-body">{path.caption}</p>
                </div>
                <details className="group text-sm leading-relaxed">
                  <summary className="cursor-pointer py-1 font-semibold text-heading">The decision and its limit <span aria-hidden="true" className="inline-block text-muted group-open:rotate-180">▾</span></summary>
                  <p className="mt-2 text-body">{path.decision}</p>
                  <p className="mt-2 text-muted">
                    <strong className="text-heading">Limit. </strong>{path.limit}
                  </p>
                </details>
                <div className="mt-auto border-t border-line pt-3">
                  <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={path.demo}>
                    {path.action} <span aria-hidden="true">→</span>
                  </Link>
                  <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium text-body">
                    <a className="underline underline-offset-4 hover:text-link" href={path.source}>Source</a>
                    <a className="underline underline-offset-4 hover:text-link" href={path.test}>Tests</a>
                    <a className="underline underline-offset-4 hover:text-link" href={path.report}>{path.id === "ml" ? "Study plan" : path.id === "backend" ? "Raw data" : "Report"}</a>
                  </div>
                </div>
              </Card>
            </article>
          ))}
        </div>
      </Section>

      <Section title="Checks and further reading">
        <p data-testid="checks" className="max-w-3xl leading-relaxed text-body">
          Run <code className="code-inline">make check</code> offline for unit, property and simulation tests.
          The CI workflow defines {data.project.ci_jobs.length} jobs.
        </p>
        <details className="rounded-xl border border-line bg-card">
          <summary className="flex cursor-pointer items-center justify-between p-4 font-semibold text-heading">
            Code, design notes and operations <span aria-hidden="true">↕</span>
          </summary>
          <ul className="grid gap-3 border-t border-line p-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
            {reading.map((item) => (
              <li key={item.path}><a className="font-medium text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={file(item.path)}>{item.text}</a></li>
            ))}
          </ul>
        </details>
      </Section>
    </Container>
  );
}
