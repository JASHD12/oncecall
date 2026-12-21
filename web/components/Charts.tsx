// The drawings of the results page (T212): plain HTML and CSS. Every count and every
// position comes from site.json; nothing is computed here. A state has a shape as well as a
// colour, every row says its result in words, and the full table is below each drawing.
import type { ReactNode } from "react";
import { Card } from "@/components/ui";
import type { Site } from "@/lib/data";

const MARK = {
  repeats: "bg-repeat",
  safe: "border-2 border-once bg-once-soft",
} as Record<string, string>;

/** What the marks of a drawing mean. */
function Legend({ items }: { items: [ReactNode, string][] }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
      {items.map(([mark, text]) => (
        <li key={text} className="flex items-center gap-1.5">{mark}{text}</li>
      ))}
    </ul>
  );
}

const square = (state: string, title?: string, key?: string) => (
  <span key={key} title={title} aria-hidden="true" className={`size-3.5 rounded-sm ${MARK[state] ?? "border-2 border-dashed border-line-strong"}`} />
);

/** One square per write tool of a server: sent again directly, and through the proxy. */
export function AuditChart({ servers }: { servers: Site["audit"]["servers"] }) {
  const group = (s: Site["audit"]["servers"][number], side: "direct" | "proxied", count: number) => (
    <span className="flex items-center justify-between gap-2 whitespace-nowrap sm:justify-start">
      <span className="flex gap-0.5">{s.tools.map((t) => square(t[side], `${t.case}: ${t[side]}`, t.case))}</span>
      <span className="text-xs tabular-nums text-muted">
        <span className="sr-only">{side === "direct" ? "sent again directly: " : "through the proxy: "}</span>
        {count} of {s.cases}
        <span className="sr-only"> repeated</span>
      </span>
    </span>
  );
  const columns = "grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 sm:grid-cols-[minmax(0,1.6fr)_1fr_1fr]";
  return (
    <Card className="space-y-3" data-testid="audit-chart">
      <Legend items={[[square("repeats"), "repeated its effect"], [square("safe"), "did not"]]} />
      <div className={`${columns} border-b border-line pb-1 text-xs font-semibold text-heading`} aria-hidden="true">
        <span>Server</span><span>Sent again directly</span><span className="hidden sm:block">Through the proxy</span>
      </div>
      <ul className="space-y-2">
        {servers.map((s) => (
          <li key={s.server} className={`${columns} items-center text-sm`}>
            <span className="truncate font-medium text-heading" title={s.server}>{s.short}</span>
            {group(s, "direct", s.repeated)}
            <span className="hidden sm:block">{group(s, "proxied", s.proxied_repeated)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const dots = (count: number) => (
  <span aria-hidden="true" className="flex gap-1">
    {Array.from({ length: count }, (_, i) => (
      <span key={i} className={`size-3.5 rounded-full ${count > 1 ? "bg-repeat" : "border-2 border-once bg-once-soft"}`} />
    ))}
  </span>
);

/** One dot per payment, for each framework setting that repeated at least once. */
export function FrameworkChart({ settings, faults, name }: {
  settings: Site["frameworks"]["settings"]; faults: string[]; name: (id: string) => string;
}) {
  return (
    <Card className="space-y-3">
      <table className="w-full text-sm" data-testid="framework-chart">
        <caption className="sr-only">Payments made for one request, for the settings that repeated</caption>
        <thead>
          <tr className="border-b border-line text-left align-bottom text-xs text-heading">
            <th scope="col" className="pb-2 pr-2">Framework and setting</th>
            {faults.map((f) => <th key={f} scope="col" className="w-[21%] pb-2 pr-1">{name(f)}</th>)}
          </tr>
        </thead>
        <tbody>
          {settings.repeating.map((s) => (
            <tr key={s.framework + s.option}>
              <th scope="row" className="py-1.5 pr-2 text-left font-medium text-heading">
                {s.framework} <span className="block font-mono text-xs font-normal text-muted [overflow-wrap:anywhere]">{s.option}</span>
              </th>
              {faults.map((f) => {
                const n = (s.effects as Record<string, number>)[f];
                return <td key={f} className="py-1.5"><span className="flex items-center gap-2">{dots(n)}<span className="text-xs tabular-nums text-muted">{n}</span></span></td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-line pt-3 text-sm text-muted">
        One dot is one payment. The other {settings.others} of {settings.all} settings paid once in every case, every default among them.
      </p>
    </Card>
  );
}

const VERDICT: Record<string, { mark: string; cls: string }> = {
  safe: { mark: "✓", cls: "bg-once-soft text-once" },
  repeats: { mark: "2×", cls: "bg-repeat text-card" },
  silent_replay: { mark: "≠", cls: "bg-held-soft text-held ring-1 ring-inset ring-held" },
};

/** Libraries by hard case; each cell has a sign as well as a colour. */
export function LibraryGrid({ rows, cases, name }: {
  rows: Site["libraries"]["rows"]; cases: string[]; name: (id: string) => string;
}) {
  const keys = [...new Set(rows.map((r) => `${r.library}|${r.setting}`))];
  const cell = (verdict?: string) => {
    const v = verdict ? VERDICT[verdict] : undefined;
    return (
      <span title={verdict && name(verdict)} className={`flex h-7 items-center justify-center rounded-md text-xs font-bold ${v?.cls ?? "bg-subtle text-muted"}`}>
        <span aria-hidden="true">{v?.mark ?? "–"}</span><span className="sr-only">{verdict ? name(verdict) : "not run"}</span>
      </span>
    );
  };
  return (
    <Card className="space-y-3">
      <Legend items={[
        [<b key="s" aria-hidden="true" className="text-once">✓</b>, "one payment"],
        [<b key="r" aria-hidden="true" className="text-repeat">2×</b>, "paid twice"],
        [<b key="q" aria-hidden="true" className="text-held">≠</b>, "other arguments, old answer"],
      ]} />
      <table className="w-full table-fixed border-separate border-spacing-0.5 text-sm" data-testid="library-chart">
        <caption className="sr-only">Protection libraries in five hard cases</caption>
        <thead>
          <tr className="align-bottom text-[11px] leading-tight text-heading sm:text-xs">
            <th scope="col" className="w-[30%] pb-1 text-left">Library, setting</th>
            {cases.map((c) => <th key={c} scope="col" className="pb-1 font-semibold [overflow-wrap:anywhere]">{name(c)}</th>)}
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const [library, setting] = k.split("|");
            return (
              <tr key={k}>
                <th scope="row" className="text-left text-xs font-medium leading-tight text-heading sm:text-sm">
                  {library} <span className="block font-mono text-[11px] font-normal text-muted sm:inline">{setting}</span>
                </th>
                {cases.map((c) => (
                  <td key={c}>{cell(rows.find((r) => r.library === library && r.setting === setting && r.case === c)?.verdict)}</td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}

/** Share of episodes with a repeated effect, with its 95% interval. */
export function IntervalChart({ data, name }: { data: Site["replication"]["intervals"]; name: (id: string) => string }) {
  return (
    <Card className="space-y-4" data-testid="interval-chart">
      <ul className="space-y-3">
        {data.rows.map((r) => (
          <li key={r.protection} className="grid items-center gap-x-4 gap-y-1 text-sm sm:grid-cols-[13rem_1fr]">
            <span className="flex justify-between gap-2 sm:block">
              <span className="font-medium text-heading">{name(r.protection)}</span>
              <span className="text-xs tabular-nums text-muted sm:block">
                {r.repeated} of {r.episodes}<span className="sr-only">, 95% interval {r.low} to {r.high}</span>
              </span>
            </span>
            <span aria-hidden="true" title={`95% interval ${r.low} to ${r.high}`} className="relative mx-2 block h-6">
              <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
              <span className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-accent-line" style={{ left: `${r.at.low}%`, right: `calc(100% - ${r.at.high}%)` }} />
              <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-card" style={{ left: `${r.at.rate}%` }} />
            </span>
          </li>
        ))}
        <li aria-hidden="true" className="grid text-xs text-muted sm:grid-cols-[13rem_1fr] sm:gap-x-4">
          <span className="relative mx-2 block h-4 sm:col-start-2">
            {data.ticks.map((t) => <span key={t.label} className="absolute -translate-x-1/2" style={{ left: `${t.at}%` }}>{t.label}</span>)}
          </span>
        </li>
      </ul>
      <p className="border-t border-line pt-3 text-sm text-muted">
        Dot: share of episodes in which the effect happened twice. Bar: 95% interval. All four overlap, so this run does not
        show that a protection helps.
      </p>
    </Card>
  );
}

/** Median times as bars from one baseline. */
export function DelayChart({ overhead: o }: { overhead: Site["overhead"] }) {
  const rows = [
    ["Direct call", o.direct_median_ms, o.bars.direct],
    ["Through the proxy, first call", o.proxied_new_median_ms, o.bars.proxied_new],
    ["Through the proxy, a retry", o.proxied_replay_median_ms, o.bars.proxied_replay],
  ] as const;
  return (
    <Card>
      <dl className="space-y-3">
        {rows.map(([label, ms, length]) => (
          <div key={label} className="grid items-center gap-x-4 gap-y-1 text-sm sm:grid-cols-[13rem_1fr]">
            <dt className="font-medium text-heading">{label}</dt>
            <dd className="flex items-center gap-2 pr-16">
              <span aria-hidden="true" className="h-4 shrink-0 rounded-r bg-accent" style={{ width: `${length}%` }} />
              <span className="whitespace-nowrap tabular-nums">{ms} ms</span>
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
