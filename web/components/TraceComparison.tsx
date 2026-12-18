"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { recordedRun, type Choice } from "@/lib/api";
import { outcome, OUTCOMES } from "@/components/TraceEvents";
import type { TraceData } from "@/components/Trace";

export function TraceComparison({ choice }: { choice: Choice }) {
  const { scenario, fault, offers } = choice;
  const [pair, setPair] = useState<TraceData[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    Promise.all(["none", "oncecall"].map(protection => recordedRun({ scenario, fault, offers, protection })))
      .then(([a, b]) => { if (!cancelled) setPair(a && b ? [a, b] : []); })
      .catch(() => { if (!cancelled) setPair([]); });
    return () => { cancelled = true; };
  }, [scenario, fault, offers]);

  return (
    <section aria-labelledby="compare" data-testid="comparison" className="space-y-3">
      <div>
        <h2 id="compare" className="text-xl font-bold tracking-tight text-ink">Recorded comparison</h2>
        <p className="mt-1 text-sm text-slate-600">Two scripted runs use the same action, fault and service capability. Only protection changes.</p>
      </div>
      {!pair ? <p role="status">Loading recordings…</p> : pair.length === 0 ?
        <p role="status">No paired recordings for these settings.</p> :
        <div className="grid gap-3 sm:grid-cols-2" aria-live="polite">
          {pair.map(t => {
            const state = outcome(t);
            const { style, title } = OUTCOMES[state];
            const name = t.choice.protection === "none" ? "Without OnceCall" : "With OnceCall";
            return (
              <Link key={t.id} href={`/trace/?id=${encodeURIComponent(t.id)}`} data-state={state}
                className="group min-w-0 space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm hover:border-brand-500 sm:p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold text-ink">{name}</h3>
                  <span className={`rounded-full border px-2.5 py-1 text-xs font-bold ${style}`}>{title}</span>
                </div>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="text-sm text-slate-600"><strong className="mr-1 text-3xl font-semibold tabular-nums text-ink">{t.effects}</strong> service effect{t.effects === 1 ? "" : "s"}</p>
                  <span className="text-sm font-semibold text-brand-700 group-hover:underline">Inspect trace →</span>
                </div>
              </Link>
            );
          })}
        </div>}
    </section>
  );
}
