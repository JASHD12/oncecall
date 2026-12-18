"use client";

// One run told as steps that appear in turn (T196, T198): who did what, and whether the
// service's own record gained an effect. The count at the end is the run's `effects`,
// from the service's ground truth, which the agent never sees.
import type { Step, TraceData } from "@/components/Trace";
import { outcome, OUTCOMES } from "@/components/TraceEvents";

// The service effect count and the proxy verdict answer different questions.
export function paymentTone(run: TraceData) {
  switch (outcome(run)) {
    case "repeated": return "bg-red-500/15 text-red-300 ring-red-400/40";
    case "confirmed": return "bg-emerald-500/15 text-emerald-300 ring-emerald-400/40";
    case "none": return "bg-slate-500/15 text-slate-300 ring-slate-400/40";
    default: return "bg-amber-500/15 text-amber-200 ring-amber-400/40";
  }
}

const ACTOR: Record<string, string> = { agent: "Agent", service: "Service", oncecall: "oncecall" };

/** Plain words for one step of a run. */
export function sentence(s: Step & { effects_now?: number }, earlier: number): string {
  const effect = s.effects_now ?? 0;
  if (s.actor === "agent" && s.event === "calls") {
    return (s.attempt ?? 1) > 1 ? `retries ${s.detail ?? "the call"}` : `calls ${s.detail ?? "the tool"}`;
  }
  if (s.actor === "service") {
    if (s.event === "failed") {
      const why = (s.detail ?? "").replace(/^.*?:\s*/, "").replace(/_/g, " ");
      return effect > 0 ? `does it, but the answer fails (${why})` : `fails before doing it (${why})`;
    }
    if (effect > 0) return earlier > 0 ? "does it again" : "does it and answers";
    return "recognises the retry: nothing new happens";
  }
  if (s.actor === "oncecall" && s.event === "refused") return "cannot tell if it happened, so it holds the call for a person";
  return [s.event, s.detail].filter(Boolean).join(" ");
}

export function RunStory({
  run,
  title,
  unit = "Payments made",
  playKey = 0,
  stepMs = 650,
  testid,
  showCount = true,
}: {
  run: TraceData;
  showCount?: boolean;
  title?: string;
  unit?: string;
  playKey?: number;
  stepMs?: number;
  testid?: string;
}) {
  let seen = 0;
  const lines = run.steps.map((s) => {
    const st = s as Step & { effects_now?: number };
    const text = sentence(st, seen);
    const add = st.effects_now ?? 0;
    seen += add;
    return { actor: st.actor, text, add, attempt: st.attempt };
  });
  const state = outcome(run);
  return (
    <div key={playKey} className="space-y-3">
      {title && <p className="text-sm font-semibold text-slate-300">{title}</p>}
      <ol className="space-y-2">
        {lines.map((l, i) => (
          <li
            key={i}
            className="rise flex items-start gap-2 rounded-lg bg-white/5 px-3 py-2 text-sm ring-1 ring-inset ring-white/10"
            style={{ animationDelay: `${i * stepMs}ms` }}
          >
            <span className="mt-0.5 w-16 shrink-0 text-xs font-semibold uppercase tracking-wide text-slate-400">{ACTOR[l.actor] ?? l.actor}</span>
            <span className="min-w-0 flex-1 text-slate-100 [overflow-wrap:anywhere]">{l.text}</span>
            {l.add > 0 && <span className="shrink-0 rounded bg-white/10 px-1.5 text-xs font-semibold text-slate-200">+{l.add}</span>}
          </li>
        ))}
      </ol>
      {showCount && (
      <div
        data-testid={testid}
        data-state={state}
        className={`rise flex items-center justify-between rounded-xl px-4 py-3 ring-1 ring-inset ${paymentTone(run)}`}
        style={{ animationDelay: `${lines.length * stepMs}ms` }}
      >
        <span className="text-sm">{unit}<strong className="block">{OUTCOMES[state].title}</strong></span>
        <span className="text-3xl font-bold">{run.effects}</span>
      </div>
      )}
    </div>
  );
}
