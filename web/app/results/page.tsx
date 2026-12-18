import type { Metadata } from "next";
import Link from "next/link";
import { API_URL, data } from "@/lib/data";
import recorded from "@/data/recorded.json";
import { CaseStudies } from "@/components/CaseStudies";
import { Badge, Bar, ButtonLink, Card, Container, PageHeader, Section, Stat, toneOf } from "@/components/ui";

export const metadata: Metadata = {
  title: "Results",
  description: "An audit of open-source MCP servers, agent frameworks and protection libraries under injected faults, and a pre-registered replication with a real model.",
};

// Results at a glance (T197). Every number and percentage is from site.json; the page
// only groups rows for display and looks up plain-word labels (`labels`).
const labels = data.labels as Record<string, string>;
const L = (id: string) => labels[id] ?? id.replace(/_/g, " ");

export default function Results() {
  const a = data.audit;
  const f = data.frameworks;
  const r = data.replication;
  const o = data.overhead;

  // Group for display: framework + option rows, fault columns.
  const faults = [...new Set(f.rows.map((x) => x.fault))];
  const fwKeys = [...new Set(f.rows.map((x) => `${x.framework}|${x.option}`))];
  const fwCell = (key: string, fault: string) => f.rows.find((x) => `${x.framework}|${x.option}` === key && x.fault === fault);

  const cases = [...new Set(data.libraries.rows.map((x) => x.case))];
  const libKeys = [...new Set(data.libraries.rows.map((x) => `${x.library}|${x.setting}`))];
  const libCell = (key: string, c: string) => data.libraries.rows.find((x) => `${x.library}|${x.setting}` === key && x.case === c);

  return (
    <Container>
      <PageHeader
        eyebrow="Results"
        title="What happens when a tool call is retried"
        lead={
          <p>
            Each case breaks the answer to a write call after the action happened, retries once, and counts how many
            times the action really happened, from the service&apos;s own state. One is safe; two is a repeat.{" "}
            <Link className="font-semibold text-brand-600 hover:underline" href="/method/">
              Read the method and limits
            </Link>
            .
          </p>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat tone="repeat" value={`${a.summary["repeats, no claim"]} of ${a.summary.cases}`} label="MCP write-tool cases repeated" detail={`${a.summary.targets} servers, ${a.date}`} />
        <Stat tone="repeat" value={`${f.repeated} of ${f.cases}`} label="agent-framework cases repeated" detail={f.date} />
        <Stat tone="brand" value={`${r.repeated} in ${r.scored}`} label="real-model episodes repeated" detail={`IdempotencyBench, ${r.adapters} frameworks`} />
        <Stat tone="once" value={`+${o.added_median_ms} ms`} label="median proxy cost per call" detail={`${o.calls} calls`} />
      </div>

      <CaseStudies
        without={recorded.runs["pay_invoice|lost_response|keys|none"]}
        protectedRun={recorded.runs["pay_invoice|lost_response|keys|oncecall"]}
        replication={r}
        cases={data.cases}
        repository={data.project.repository}
      />

      <Section
        id="audit"
        title="MCP server audit"
        lead={
          <p data-testid="audit-summary">
            {a.summary.targets} servers, {a.summary.cases} write-tool cases: {a.summary["false hint"]} with a false hint,{" "}
            {a.summary["repeats, no claim"]} repeated without claiming to be safe, {a.summary.safe} safe ({a.round},{" "}
            {a.date}). What this means: in widely used servers, many write tools repeat their effect when a client retries after a lost
            answer; none of them claimed to be safe, so the client has to bring its own protection.
          </p>
        }
      >
        <Card flush className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Server</th>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5 text-right">Repeated</th>
                <th className="w-2/5 px-4 py-2.5">Share of its write-tool cases</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {a.servers.map((s) => (
                <tr key={s.server}>
                  <td className="px-4 py-2 font-medium text-ink">{s.server}</td>
                  <td className="px-4 py-2 font-mono text-xs text-slate-500">{s.version}</td>
                  <td className="px-4 py-2 text-right tabular-nums">
                    {s.repeated} of {s.cases}
                  </td>
                  <td className="px-4 py-2">
                    <div className="flex items-center gap-3">
                      <Bar share={s.share} label={`${s.share}%`} />
                      <span className="w-10 shrink-0 text-right text-xs tabular-nums text-slate-500">{s.share}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <details className="rounded-xl border border-slate-200 bg-white p-4">
          <summary className="cursor-pointer text-sm font-semibold text-ink">The {a.repeated.length} cases that repeated</summary>
          <ul className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {a.repeated.map((x, i) => (
              <li key={i} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                <span className="text-slate-600">{x.server}</span>
                <code className="code-inline">{x.case}</code>
              </li>
            ))}
          </ul>
        </details>
      </Section>

      <Section
        id="frameworks"
        title="Agent frameworks"
        lead={`${f.cases} cases on ${f.date}: each framework and option, under three faults. The effect happened more than once in ${f.repeated}. What this means: the defaults did not repeat; the retry options did, and the model was told the call succeeded.`}
      >
        <Card flush className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Framework</th>
                <th className="px-4 py-2.5">Option</th>
                {faults.map((x) => (
                  <th key={x} className="px-4 py-2.5 text-center normal-case tracking-normal">
                    {L(x)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {fwKeys.map((k) => {
                const [fw, option] = k.split("|");
                return (
                  <tr key={k}>
                    <td className="px-4 py-2 font-medium text-ink">{fw}</td>
                    <td className="px-4 py-2 font-mono text-xs text-slate-500">{option}</td>
                    {faults.map((x) => {
                      const c = fwCell(k, x);
                      return (
                        <td key={x} className="px-4 py-2 text-center">
                          {c ? <Badge tone={c.effects > 1 ? "repeat" : "once"}>{c.effects > 1 ? `${c.effects}×` : `${c.effects}`}</Badge> : <span className="text-slate-300">–</span>}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
        <p className="text-xs text-slate-500">Each cell is how many times the payment happened. Red: more than once.</p>
      </Section>

      <Section
        id="libraries"
        title="Protection libraries"
        lead="Idempotency libraries, each wrapping the same simulated payment under its default and other settings, in five hard cases. Every call runs in its own process, so a kill is a real kill. The reference layer of this project is in the first rows."
      >
        {!data.libraries.named && (
          <p className="text-sm text-slate-600">Library names are withheld until their maintainers have had time to respond.</p>
        )}
        <Card flush className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Library</th>
                <th className="px-4 py-2.5">Setting</th>
                {cases.map((c) => (
                  <th key={c} className="px-3 py-2.5 text-center normal-case tracking-normal">
                    {L(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {libKeys.map((k) => {
                const [lib, setting] = k.split("|");
                return (
                  <tr key={k}>
                    <td className="px-4 py-2 font-medium text-ink">{lib}</td>
                    <td className="px-4 py-2 font-mono text-xs text-slate-500">{setting}</td>
                    {cases.map((c) => {
                      const cell = libCell(k, c);
                      return (
                        <td key={c} className="px-3 py-2 text-center">
                          {cell ? <Badge tone={toneOf(cell.verdict)}>{L(cell.verdict)}</Badge> : <span className="text-slate-300">–</span>}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
        <p className="text-xs text-slate-500">
          Silent replay: same key, other arguments, and the caller was told it worked.
        </p>
      </Section>

      <Section id="overhead" title="Cost of the proxy" lead={`Median over ${o.calls} calls on ${o.machine}.`}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Stat value={`${o.direct_median_ms} ms`} label="direct call" />
          <Stat tone="brand" value={`${o.proxied_new_median_ms} ms`} label="through the proxy, new call" />
          <Stat tone="once" value={`${o.proxied_replay_median_ms} ms`} label="through the proxy, replayed call" />
        </div>
      </Section>

      <Section id="replication" title="Replication on IdempotencyBench, with a real model">
        <Card className="space-y-3">
          <p data-testid="replication" className="leading-relaxed text-slate-700">
            Claude Haiku 5.5 through {r.adapters} agent frameworks, {r.scored} episodes: the effect repeated in {r.repeated};
            without any protection in {r.repeated_without_protection} of {r.without_protection}. The model checked the
            benchmark&apos;s list of effects before retrying, so there was almost nothing for a protection to prevent. Cost{" "}
            {r.usd} USD. Data: <code className="code-inline">{r.source}</code>; report:{" "}
            <code className="code-inline">docs/REPLICATION.md</code>.
          </p>
          <ButtonLink href="/explore/" variant="secondary">
            Explore every episode →
          </ButtonLink>
        </Card>
      </Section>

      <Section id="data" title="Download the data">
        <div data-testid="downloads" className="flex flex-wrap gap-3">
          {Object.keys(data.sources).map((name) => (
            <a
              key={name}
              className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-ink ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
              href={`${API_URL}/api/results/${name}`}
            >
              {name} (JSON)
            </a>
          ))}
        </div>
        {data.project.dataset && (
          <p className="text-sm text-slate-600">
            The same results as a{" "}
            <a className="font-semibold text-brand-600 hover:underline" data-testid="dataset-link" href={data.project.dataset}>
              dataset on the Hugging Face Hub
            </a>
            , with a data card.
          </p>
        )}
        <p className="text-sm text-slate-600">
          Every playground run has a trace at <code className="code-inline">/api/traces/&lt;id&gt;</code>.
        </p>
        <p data-testid="licence" className="text-sm text-slate-600">
          {data.licence}
        </p>
        <p className="text-xs text-slate-500">Sources: {Object.values(data.sources).join(", ")}.</p>
      </Section>
    </Container>
  );
}
