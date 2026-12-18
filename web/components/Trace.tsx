"use client";

import { Badge, Card } from "@/components/ui";
import { sentence } from "@/components/RunStory";

export type Step = { actor: string; event: string; detail?: string; attempt?: number };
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

const DOT: Record<string, string> = { agent: "bg-slate-500", service: "bg-brand-500", oncecall: "bg-held" };

/** One run in full: the verdict, what the agent saw, the timeline and the ground truth. */
export function Trace({ t }: { t: TraceData }) {
  const bad = t.effects > 1;
  let seen = 0;
  return (
    <section data-testid="trace" className="space-y-4">
      <div
        className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-4 ring-1 ring-inset ${
          bad ? "bg-repeat-soft ring-red-200" : "bg-once-soft ring-emerald-200"
        }`}
      >
        <p data-testid="verdict" className={`text-lg font-semibold ${bad ? "text-repeat" : "text-once"}`}>
          The service did the action {t.effects} time{t.effects === 1 ? "" : "s"} ({t.verdict}).
        </p>
        <div className="flex flex-wrap gap-2">
          <Badge>{t.choice.scenario}</Badge>
          <Badge>fault: {t.choice.fault}</Badge>
          <Badge>offers: {t.choice.offers}</Badge>
          <Badge tone={t.choice.protection === "oncecall" ? "brand" : "neutral"}>protection: {t.choice.protection}</Badge>
        </div>
      </div>
      {t.recorded && (
        <p data-testid="recorded" className="text-sm font-semibold text-held">
          Recorded run: played from the site, not from the live demo. The live demo runs the same scripted agent.
        </p>
      )}
      <p className="text-sm text-slate-600">
        Run <code className="code-inline">{t.id}</code>.{" "}
        {t.live ? `Live model ${t.model ?? ""}, ${t.usd} USD; it stopped because ${t.stopped ?? "it was done"}.` : "Scripted agent, no model."}
      </p>
      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <h3 className="font-semibold text-ink">What happened, step by step</h3>
          <ol className="relative mt-4 space-y-4 border-l border-slate-200 pl-5">
            {t.steps.map((s, i) => {
              const st = s as Step & { effects_now?: number };
              const text = sentence(st, seen);
              seen += st.effects_now ?? 0;
              return (
                <li key={i} className="relative text-sm">
                  <span className={`absolute -left-[26px] top-1 h-3 w-3 rounded-full ring-4 ring-white ${DOT[s.actor] ?? "bg-slate-400"}`} />
                  <p>
                    <b className="text-ink">{s.actor}</b> {s.event} {s.detail ?? ""}
                    {(st.effects_now ?? 0) > 0 && (
                      <Badge tone="repeat" className="ml-2">
                        +{st.effects_now} effect
                      </Badge>
                    )}
                  </p>
                  <p className="text-xs text-slate-500">{text}</p>
                </li>
              );
            })}
          </ol>
        </Card>
        <div className="space-y-4">
          <Card>
            <h3 className="font-semibold text-ink">What the agent saw</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {t.agent_saw.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </Card>
          <Card>
            <h3 className="font-semibold text-ink">What the service really did (ground truth)</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {t.ground_truth.map((g) => (
                <li key={g.seq}>
                  {g.tool} {g.reference} at step {g.step}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      {t.decisions.length > 0 && (
        <Card>
          <h3 className="font-semibold text-ink">oncecall decision log</h3>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-ink p-3 font-mono text-xs leading-relaxed text-slate-200">
            {t.decisions.map((d) => JSON.stringify(d)).join("\n")}
          </pre>
        </Card>
      )}
    </section>
  );
}
