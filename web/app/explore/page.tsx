"use client";

// Results explorer. Every value is looked up in web/data/cube.json, which
// `oncecall site-data` computes from the stored results; the page does no arithmetic.
import { useState } from "react";
import cube from "@/data/cube.json";
import { data } from "@/lib/data";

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
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Explore the replication</h1>
      <p className="text-sm">
        {cube.label} Source: <code>{cube.source}</code>. One model and one run per cell: the numbers
        describe this run, not models in general. Episodes not scored: {cube.unscored}.
      </p>
      <form className="flex flex-wrap gap-4" onSubmit={(e) => e.preventDefault()}>
        {cube.dims.map((d, i) => (
          <label key={d.label} className="text-sm">
            {d.label}{" "}
            <select
              data-testid={`dim-${i}`}
              value={pick[i]}
              onChange={(e) => setPick(pick.map((p, j) => (j === i ? e.target.value : p)))}
              className="border"
            >
              <option value={ALL}>all</option>
              {d.values.map((v) => <option key={v} value={v}>{v}</option>)}
            </select>
          </label>
        ))}
      </form>
      {cell ? (
        <table data-testid="cell" className="text-sm">
          <tbody>
            <tr><td className="pr-4">Scored episodes</td><td data-testid="cell-n">{cell.n}</td></tr>
            <tr>
              <td className="pr-4">With a repeated effect</td>
              <td data-testid="cell-repeated">
                {cell.repeated} ({pct(cell.rate)}; 95% interval {pct(cell.low)} to {pct(cell.high)})
              </td>
            </tr>
            <tr><td className="pr-4">Successful (benchmark rule)</td><td data-testid="cell-success">{cell.success}</td></tr>
          </tbody>
        </table>
      ) : (
        <p data-testid="cell-empty">No episodes with these filters.</p>
      )}
      <details>
        <summary className="cursor-pointer text-sm">Episodes ({shown.length})</summary>
        <p className="text-xs text-slate-600">
          The tool calls of each episode are in the{" "}
          <a className="underline" data-testid="dataset-link" href={data.project.dataset}>dataset</a>&apos;s{" "}
          <code>replication_calls</code> configuration.
        </p>
        <ul className="font-mono text-xs">
          {shown.slice(0, 200).map((e) => (
            <li key={e.id}>
              {e.id} {e.repeated ? "· repeated" : ""} {e.success ? "· success" : ""}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
