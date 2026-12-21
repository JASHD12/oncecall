"use client";

import { useState } from "react";
import { Badge, ScrollCard, type Tone } from "@/components/ui";

export type Cell = string | number | { text: string; sort: string | number; tone?: Tone };

const sortKey = (c: Cell) => (typeof c === "object" ? c.sort : c);

/** The numbers behind a chart as a table. Each heading sorts its column, up and then down. */
export function SortableTable({ label, columns, rows }: { label: string; columns: string[]; rows: Cell[][] }) {
  const [by, setBy] = useState<{ column: number; down: boolean } | null>(null);
  const shown = by === null ? rows : [...rows].sort((a, b) => {
    const [x, y] = [sortKey(a[by.column]), sortKey(b[by.column])];
    const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return by.down ? -order : order;
  });
  return (
    <details className="group">
      <summary className="inline-flex min-h-10 cursor-pointer items-center text-sm font-semibold text-link hover:underline">
        {label}
        <span aria-hidden="true" className="ml-1 group-open:rotate-180">▾</span>
      </summary>
      <div className="mt-2">
        <ScrollCard label={label}>
          <table className="w-full min-w-[560px] text-sm">
            <thead className="bg-subtle text-left text-xs text-muted">
              <tr>
                {columns.map((title, i) => (
                  <th key={title} scope="col" aria-sort={by?.column === i ? (by.down ? "descending" : "ascending") : undefined} className="p-0 font-semibold">
                    <button type="button" className="flex w-full items-center gap-1 px-4 py-2.5 text-left hover:text-heading"
                      onClick={() => setBy({ column: i, down: by?.column === i ? !by.down : false })}>
                      {title}
                      <span aria-hidden="true">{by?.column === i ? (by.down ? "↓" : "↑") : "↕"}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {shown.map((row) => (
                <tr key={row.map(sortKey).join("|")}>
                  {row.map((c, i) => (
                    <td key={columns[i]} className={`px-4 py-2 ${i === 0 ? "font-medium text-heading" : ""}`}>
                      {typeof c !== "object" ? c : c.tone ? <Badge tone={c.tone}>{c.text}</Badge> : c.text}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollCard>
      </div>
    </details>
  );
}
