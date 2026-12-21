import type { Metadata } from "next";
import Link from "next/link";
import { API_URL, data } from "@/lib/data";
import recorded from "@/data/recorded.json";
import { CaseStudies } from "@/components/CaseStudies";
import { AuditChart, DelayChart, FrameworkChart, IntervalChart, LibraryGrid } from "@/components/Charts";
import { SortableTable } from "@/components/SortableTable";
import { ButtonLink, Container, PageHeader, Section, toneOf } from "@/components/ui";

export const metadata: Metadata = {
  title: "Results",
  description: "An audit of open-source MCP servers, agent frameworks and protection libraries under injected faults, and a pre-registered replication with a real model.",
};

// Results as drawings (T197, T212). Every number and every position is from site.json; the
// page only groups rows for display and looks up plain-word labels (`labels`).
const labels = data.labels as Record<string, string>;
const L = (id: string) => labels[id] ?? id.replace(/_/g, " ");

const PARTS = [
  ["audit", "Servers"],
  ["frameworks", "Frameworks"],
  ["libraries", "Libraries"],
  ["replication", "Real model"],
  ["overhead", "Delay"],
  ["case-studies", "Cases"],
  ["data", "Data"],
] as const;

export default function Results() {
  const a = data.audit;
  const f = data.frameworks;
  const r = data.replication;
  const o = data.overhead;
  const faults = [...new Set(f.rows.map((x) => x.fault))];
  const cases = [...new Set(data.libraries.rows.map((x) => x.case))];

  return (
    <Container>
      <PageHeader
        eyebrow="Results"
        title="What happens when a tool call is retried"
        lead={
          <p>
            The action happened, its reply was lost, the call was sent again. How often did it happen twice?{" "}
            <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/method/">
              Method and limits
            </Link>
          </p>
        }
      />
      <nav aria-label="Sections" className="sticky top-14 z-30 -mx-4 border-b border-line bg-page px-4 sm:-mx-6 sm:px-6">
        <ul className="flex gap-1 overflow-x-auto py-2">
          {PARTS.map(([id, title]) => (
            <li key={id}>
              <a href={`#${id}`} className="block whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium text-muted hover:bg-subtle hover:text-heading">{title}</a>
            </li>
          ))}
        </ul>
      </nav>

      <Section
        id="audit"
        title={`Servers: ${a.summary["repeats, no claim"]} of ${a.summary.cases} write tools repeated`}
        lead={
          <p data-testid="audit-summary">
            {a.summary.targets} servers, {a.summary.cases} write-tool cases ({a.date}). None of the tools that repeated
            claimed to be safe to retry. With the oncecall proxy in front ({a.proxied.date}), {a.proxied.still_repeats}{" "}
            repeated: a retry got the first answer, or the call was held for a person.
          </p>
        }
      >
        <AuditChart servers={a.servers} />
        <SortableTable
          label={`All ${a.summary.cases} cases as a table`}
          columns={["Server", "Version", "Case", "Sent again directly", "Through the proxy"]}
          rows={a.servers.flatMap((s) => s.tools.map((t) => [
            s.server, s.version, t.case,
            { text: L(t.direct), sort: t.direct, tone: toneOf(t.direct) },
            { text: L(t.proxied), sort: t.proxied, tone: toneOf(t.proxied) },
          ]))}
        />
        <p className="text-sm text-muted">
          The proxy treats a second identical call on purpose as a retry too, unless a business key tells them apart.
        </p>
      </Section>

      <Section
        id="frameworks"
        title={`Agent frameworks: ${f.repeated} of ${f.cases} cases repeated`}
        lead={`The defaults did not repeat (${f.date}). The retry options did, and the model was told that the call succeeded.`}
      >
        <FrameworkChart settings={f.settings} faults={faults} name={L} />
        <SortableTable
          label={`All ${f.cases} cases as a table`}
          columns={["Framework", "Setting", "Failure", "Payments"]}
          rows={f.rows.map((x) => [
            x.framework, x.option, L(x.fault),
            { text: String(x.effects), sort: x.effects, tone: x.effects > 1 ? "repeat" : "once" },
          ])}
        />
      </Section>

      <Section
        id="libraries"
        title="Protection libraries in five hard cases"
        lead="Each library wraps the same simulated payment in its own process, so a kill is a real kill. “Reference” is this project."
      >
        <LibraryGrid rows={data.libraries.rows} cases={cases} name={L} />
        <SortableTable
          label={`All ${data.libraries.rows.length} results as a table`}
          columns={["Library", "Setting", "Case", "Payments", "Result"]}
          rows={data.libraries.rows.map((x) => [
            x.library, x.setting, L(x.case), x.effects, { text: L(x.verdict), sort: x.verdict, tone: toneOf(x.verdict) },
          ])}
        />
        {!data.libraries.named && (
          <p className="text-sm text-muted">Library names are withheld until their maintainers have had time to respond.</p>
        )}
      </Section>

      <Section
        id="replication"
        title={`A real model: ${r.repeated} of ${r.scored} episodes repeated`}
        lead={
          <p data-testid="replication">
            Claude Haiku 5.5 through {r.adapters} agent frameworks: the effect repeated in {r.repeated}; without any
            protection in {r.repeated_without_protection} of {r.without_protection}. The model checked the benchmark&apos;s list
            of effects before retrying, so there was almost nothing to prevent. Cost {r.usd} USD.
          </p>
        }
      >
        <IntervalChart data={r.intervals} name={(id) => (id === "none" ? "no protection" : L(id))} />
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <ButtonLink href="/explore/" variant="secondary">Explore every episode →</ButtonLink>
          <a className="text-sm font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={`${data.project.repository}/blob/main/docs/REPLICATION.md`}>Report</a>
        </div>
      </Section>

      <Section
        id="overhead"
        title={`The proxy adds ${o.added_median_ms} ms per call`}
        lead={`Median of ${o.calls} calls on ${o.machine}.`}
      >
        <DelayChart overhead={o} />
      </Section>

      <CaseStudies
        without={recorded.runs["pay_invoice|lost_response|keys|none"]}
        protectedRun={recorded.runs["pay_invoice|lost_response|keys|oncecall"]}
        replication={r}
        cases={data.cases}
        repository={data.project.repository}
      />

      <Section id="data" title="Download the data">
        <div data-testid="downloads" className="flex flex-wrap gap-3">
          {Object.keys(data.sources).map((name) => (
            <a
              key={name}
              className="rounded-lg bg-card px-4 py-2 text-sm font-semibold text-heading ring-1 ring-inset ring-line-strong hover:bg-subtle"
              href={`${API_URL}/api/results/${name}`}
            >
              {name} (JSON)
            </a>
          ))}
        </div>
        {data.project.dataset && (
          <p className="text-sm text-muted">
            The same results as a{" "}
            <a className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" data-testid="dataset-link" href={data.project.dataset}>
              dataset on the Hugging Face Hub
            </a>
            , with a data card.
          </p>
        )}
        <p data-testid="licence" className="text-xs text-muted">
          {data.licence} Every playground run has a trace at <code className="code-inline">/api/traces/&lt;id&gt;</code>.
        </p>
      </Section>
    </Container>
  );
}
