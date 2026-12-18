"use client";

// Results explorer. Every value is looked up in web/data/cube.json, which
// `oncecall site-data` computes from the stored results; the page does no arithmetic.
import { useState } from "react";
import cube from "@/data/cube.json";
import { data } from "@/lib/data";
import { Card, Container, PageHeader } from "@/components/ui";

type Cell = { n: number; repeated: number; rate: number; low: number; high: number; success: number };
const cells = cube.cells as Record<string, Cell>;
const ALL = "*";

function pct(x: number): string {
  return `${(x * 100).toFixed(1)}%`;
}

export default function Explore() {
  const [pick, setPick] = useState<string[]>(cube.dims.map(() => ALL));
  const key = pick.join("|");
  const cell = cells[key];
  const shown = cube.episodes.filter((e) => e.dims.every((d, i) => pick[i] === ALL || pick[i] === d));

  return (
    <Container>
      <PageHeader
        eyebrow="Explore the data"
        title="Explore the replication"
        lead={
          <p>
            Every episode of the real-model run on IdempotencyBench. Filter by framework, failure, protection or task
            and see how often the action repeated, with a 95% interval. {cube.label} Source:{" "}
            <code className="code-inline">{cube.source}</code>. One model and one run per cell: the numbers describe this
            run, not models in general. Episodes not scored: {cube.unscored}.
          </p>
        }
      />
      <div className="space-y-6">
        <Card>
          <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" onSubmit={(e) => e.preventDefault()}>
            {cube.dims.map((d, i) => (
              <label key={d.label} className="flex min-w-0 flex-col gap-1.5 text-sm font-medium capitalize text-ink">
                {d.label}
                <select
                  data-testid={`dim-${i}`}
                  value={pick[i]}
                  onChange={(e) => setPick(pick.map((p, j) => (j === i ? e.target.value : p)))}
                  className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal normal-case shadow-sm"
                >
                  <option value={ALL}>all</option>
                  {d.values.map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </form>
        </Card>
        {cell ? (
          <div data-testid="cell" className="grid gap-4 sm:grid-cols-3">
            <Card>
              <p className="text-sm text-slate-500">Scored episodes</p>
              <p data-testid="cell-n" className="mt-1 text-3xl font-bold text-ink">{cell.n}</p>
            </Card>
            <Card>
              <p className="text-sm text-slate-500">With a repeated effect</p>
              <p data-testid="cell-repeated" className="mt-1 text-ink">
                <span className="text-3xl font-bold text-repeat">{cell.repeated}</span>{" "}
                <span className="text-sm text-slate-600">
                  ({pct(cell.rate)}; 95% interval {pct(cell.low)} to {pct(cell.high)})
                </span>
              </p>
            </Card>
            <Card>
              <p className="text-sm text-slate-500">Successful (benchmark rule)</p>
              <p data-testid="cell-success" className="mt-1 text-3xl font-bold text-once">{cell.success}</p>
            </Card>
          </div>
        ) : (
          <p data-testid="cell-empty" className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
            No episodes with these filters.
          </p>
        )}
        <details className="rounded-xl border border-slate-200 bg-white p-4">
          <summary className="cursor-pointer text-sm font-semibold text-ink">Episodes ({shown.length})</summary>
          <p className="mt-2 text-xs text-slate-500">
            The tool calls of each episode are in the{" "}
            <a className="font-semibold text-brand-600 hover:underline" data-testid="dataset-link" href={data.project.dataset}>
              dataset
            </a>
            &apos;s <code className="code-inline">replication_calls</code> configuration.
          </p>
          <ul className="mt-2 max-h-96 overflow-y-auto font-mono text-xs leading-relaxed">
            {shown.slice(0, 200).map((e) => (
              <li key={e.id} className="break-all">
                {e.id} {e.repeated ? "· repeated" : ""} {e.success ? "· success" : ""}
              </li>
            ))}
          </ul>
        </details>
      </div>
    </Container>
  );
}
