"use client";

import { useEffect, useMemo, useState } from "react";
import { Badge, Card } from "@/components/ui";
import { events, explanation, lanes, outcome, OUTCOMES } from "@/components/TraceEvents";
import { data } from "@/lib/data";

export type Step = { actor: string; event: string; detail?: string; attempt?: number; effects_now?: number };
export type TraceData = {
  id: string;
  choice: { scenario: string; fault: string; offers: string; protection: string };
  agent_saw: string[];
  effects: number;
  verdict: string;
  steps: Step[];
  decisions: Record<string, unknown>[];
  ground_truth: { seq: number; tool: string; reference: string; step: number }[];
  live: boolean;
  usd: number;
  model?: string;
  stopped?: string;
  recorded?: boolean;
};

const labels: Record<string, string> = data.labels;
const action = "inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-700 shadow-sm hover:border-brand-500 hover:text-brand-700 disabled:opacity-45 disabled:cursor-not-allowed";
const sectionLabel = "text-xs font-bold uppercase tracking-wider";

function ExportTrace({ t, step }: { t: TraceData; step: number }) {
  const [status, setStatus] = useState("");
  const [fallback, setFallback] = useState("");
  useEffect(() => {
    setStatus("");
    setFallback("");
  }, [step, t]);
  async function copy() {
    const url = new URL(`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/trace/`, window.location.origin);
    url.searchParams.set("id", t.id);
    url.searchParams.set("step", String(step));
    try {
      await navigator.clipboard.writeText(url.href);
      setStatus("Link copied");
    } catch {
      setStatus("Select and copy the link below");
      setFallback(url.href);
    }
  }

  function download() {
    const a = document.createElement("a");
    const file = new Blob([JSON.stringify(t, null, 2)], { type: "application/json" });
    a.href = URL.createObjectURL(file);
    a.download = `oncecall-${t.id}.json`;
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  return (
    <div className="min-w-0">
      <div className="flex flex-wrap gap-2">
        <button type="button" className={action} onClick={copy}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <rect x="8" y="8" width="13" height="13" rx="3" /><path d="M5 16H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v1" />
          </svg>
          Copy link
        </button>
        <button type="button" className={action} onClick={download}>Download JSON</button>
      </div>
      <p role="status" className="text-sm text-slate-700">{status}</p>
      {fallback && <input readOnly aria-label="Share link" className="w-full rounded border p-1 text-sm" value={fallback} onFocus={e => e.currentTarget.select()} />}
    </div>
  );
}

function Timeline({ t, initialStep }: { t: TraceData; initialStep: number }) {
  const list = useMemo(() => events(t), [t]);
  const last = list.length - 1;
  const [index, setIndex] = useState(Number.isInteger(initialStep) && initialStep >= 1 && initialStep <= list.length ? initialStep - 1 : 0);
  const [playing, setPlaying] = useState(false);
  const current = list[index];
  useEffect(() => {
    if (!playing) return;
    if (index >= last) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => setIndex(index + 1), 1400);
    return () => window.clearTimeout(timer);
  }, [index, last, playing]);

  const jump = (n: number) => {
    setPlaying(false);
    setIndex(n);
  };

  return (
    <Card flush className="min-w-0">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-4 sm:px-6">
        <div>
          <h3 className="text-xl font-bold tracking-tight text-ink">Event inspector</h3>
          <p className="mt-1 text-xs text-slate-600">Select an event or play the sequence. Playback speed is illustrative.</p>
        </div>
        <ExportTrace t={t} step={index + 1} />
      </header>
      {!current ? <p className="p-5">No steps were recorded for this call.</p> : (
        <div className="grid min-w-0 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
          <div className="min-w-0 px-3 py-4 sm:p-6">
            <div className="mb-5 flex flex-wrap items-center gap-2">
              <button type="button" className="min-h-10 rounded-lg bg-brand-600 px-4 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                onClick={() => { if (!playing && index === last) setIndex(0); setPlaying(!playing); }}
                disabled={last === 0}>
                <span aria-hidden="true">{playing ? "Ⅱ" : "▶"} </span>{playing ? "Pause" : "Play"}
              </button>
              <button type="button" className={action} disabled={index === last} onClick={() => jump(index + 1)}>Step <span aria-hidden="true">→</span></button>
              <button type="button" className={action} onClick={() => jump(0)}>Restart</button>
              <span className="ml-auto font-mono text-xs font-medium text-slate-600" data-testid="position">{index + 1} / {list.length}</span>
            </div>
            <div className="grid grid-cols-3 gap-x-1 pl-6 sm:pl-9">
              {lanes.map(lane => <span key={lane} className={`${sectionLabel} text-center text-slate-600`}>{lane}</span>)}
            </div>
            <div className="relative mt-2">
              <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 left-6 grid grid-cols-3 gap-x-1 sm:left-9">
                {lanes.map(lane => <div key={lane} className="mx-auto border-l border-dashed border-slate-300" />)}
              </div>
              <ol className="relative space-y-1" aria-label="Trace events">
                {list.map((event, i) => {
                  const active = i === index;
                  const lane = event.lane === "Agent" ? "col-start-1" : event.lane === "Proxy" ? "col-start-2" : "col-start-3";
                  const tone = event.lane === "Proxy" ? "bg-brand-50 text-brand-700 border-brand-200" : "bg-white text-slate-800 border-slate-300";
                  return (
                    <li key={i}>
                      <button type="button" onClick={() => jump(i)} aria-current={active ? "step" : undefined}
                        data-testid="trace-event" aria-label={`Step ${i + 1}, ${event.lane}, ${event.label}`}
                        className={`flex min-h-10 w-full items-center rounded-lg text-left hover:bg-brand-50 ${active ? "bg-brand-50 ring-1 ring-brand-200" : ""}`}>
                        <span className="w-6 shrink-0 text-center font-mono text-xs text-slate-600 sm:w-9">{i + 1}</span>
                        <span className="grid min-w-0 flex-1 grid-cols-3 gap-x-1">
                          <span className={`${lane} mx-auto w-full max-w-36 rounded-lg border px-0.5 py-2 text-center text-xs font-semibold [overflow-wrap:anywhere] sm:text-sm ${active ? "border-brand-600 bg-brand-600 text-white" : tone}`}>{event.label}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </div>
            {t.choice.protection === "none" && <p className="mt-3 text-sm text-slate-600">No proxy. The agent called the service directly.</p>}
            {list.length > t.steps.length && <p className="mt-3 text-xs text-slate-600">Proxy log entries appear in protocol order alongside the recorded call steps.</p>}
          </div>
          <div className="m-2 mt-0 min-w-0 space-y-4 rounded-xl bg-ink p-4 text-slate-200 sm:p-6 lg:mt-2 lg:ml-0" data-testid="event-detail">
            <div aria-live="polite" aria-atomic="true" className="space-y-2">
              <p className={`${sectionLabel} text-brand-200`}>Event {index + 1} · {current.lane}</p>
              <h4 className="text-2xl font-semibold tracking-tight text-white">{current.label}</h4>
              <p className="text-sm leading-relaxed [overflow-wrap:anywhere]">{current.detail}</p>
            </div>
            <dl className="divide-y divide-white/15 border-y border-white/15 font-mono text-xs">
              {Object.entries(current.raw).map(([field, value]) => (
                <div key={field} className="flex flex-wrap justify-between gap-2 py-2.5">
                  <dt className="text-slate-400">{field}</dt>
                  <dd className="max-w-full text-white [overflow-wrap:anywhere]">{String(value) || "—"}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      )}
    </Card>
  );
}

export function Trace({ t, initialStep = 1 }: { t: TraceData; initialStep?: number }) {
  const status = outcome(t);
  const { title, style } = OUTCOMES[status];
  const choice = t.choice;
  return (
    <section data-testid="trace" aria-label="Run evidence" className="min-w-0 space-y-4 [overflow-wrap:anywhere]">
      <div className={`rounded-2xl border px-4 py-4 sm:px-6 ${style}`} data-testid="outcome" data-state={status}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-2xl font-bold tracking-tight">{title}</h2>
          <p data-testid="verdict" className="text-sm font-semibold">The service did the action {t.effects} time{t.effects === 1 ? "" : "s"} ({t.verdict}).</p>
        </div>
        <p className="mt-1 text-sm">{explanation(t)}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {t.recorded && <span data-testid="recorded"><Badge tone="brand">Recorded run</Badge></span>}
        {[choice.scenario, choice.fault, choice.offers].map((v, i) => <Badge key={i}>{labels[v] ?? v}</Badge>)}
        <Badge>{choice.protection === "oncecall" ? "With oncecall" : "Without oncecall"}</Badge>
        <span className="text-xs text-slate-600">{t.live ? `Live model ${t.model ?? ""} · ${t.usd} USD · ${t.stopped ?? "Complete"}` : "Scripted agent"}</span>
      </div>
      <Timeline key={t.id} t={t} initialStep={initialStep} />
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="min-w-0">
          <h3 className="font-semibold text-ink">What the agent saw</h3>
          <ol className="mt-3 space-y-2">
            {t.agent_saw.map((s, i) => <li key={i} className="rounded-lg bg-slate-50 p-3 font-mono text-sm">{s}</li>)}
          </ol>
          {!t.agent_saw.length && <p className="text-sm">No response recorded.</p>}
        </Card>
        <Card className="min-w-0">
          <h3 className="font-semibold text-ink">Service record · Ground truth</h3>
          <p className="mt-1 text-sm text-slate-600">Final effects include late commits. Service steps are simulator ticks.</p>
          <ol className="mt-3 space-y-2">
            {t.ground_truth.map(g => <li key={g.seq} className="flex flex-wrap justify-between gap-1 rounded-lg bg-slate-50 p-3 text-sm"><code>{g.tool} · {g.reference}</code><span>Service step {g.step}</span></li>)}
          </ol>
          {!t.ground_truth.length && <p className="text-sm">No effect recorded.</p>}
        </Card>
      </div>
      {t.decisions.length > 0 && (
        <details className="rounded-xl border border-slate-200 bg-white">
          <summary className="cursor-pointer p-4 font-semibold text-ink">Proxy decision log · {t.decisions.map(d => String(d.event)).join(" → ")} <span aria-hidden="true">⌄</span></summary>
          <pre className="rounded-b-xl bg-ink p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap text-slate-100">{t.decisions.map(d => JSON.stringify(d, null, 2)).join("\n")}</pre>
        </details>
      )}
    </section>
  );
}
