"use client";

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

export function Trace({ t }: { t: TraceData }) {
  const bad = t.effects > 1;
  return (
    <section data-testid="trace" className="space-y-4">
      <p data-testid="verdict" className={bad ? "font-semibold text-red-700" : "font-semibold text-green-700"}>
        The service did the action {t.effects} time{t.effects === 1 ? "" : "s"} ({t.verdict}).
      </p>
      {t.recorded && (
        <p data-testid="recorded" className="text-sm font-semibold text-amber-800">
          Recorded run: played from the site, not from the live demo. The live demo runs the same scripted agent.
        </p>
      )}
      <p className="text-sm">
        Run <code>{t.id}</code>: {t.choice.scenario}, fault {t.choice.fault}, service offers {t.choice.offers},
        protection {t.choice.protection}. {t.live ? `Live model ${t.model ?? ""}, ${t.usd} USD; it stopped because ${t.stopped ?? "it was done"}.` : "Scripted agent, no model."}
      </p>
      <div>
        <h3 className="font-semibold">What the agent saw</h3>
        <ul className="list-disc pl-6 text-sm">{t.agent_saw.map((s, i) => <li key={i}>{s}</li>)}</ul>
      </div>
      <div>
        <h3 className="font-semibold">What happened, step by step</h3>
        <ol className="list-decimal pl-6 text-sm">
          {t.steps.map((s, i) => (
            <li key={i}>
              <b>{s.actor}</b> {s.event} {s.detail ?? ""}
            </li>
          ))}
        </ol>
      </div>
      <div>
        <h3 className="font-semibold">What the service really did (ground truth)</h3>
        <ul className="list-disc pl-6 text-sm">
          {t.ground_truth.map((g) => (
            <li key={g.seq}>
              {g.tool} {g.reference} at step {g.step}
            </li>
          ))}
        </ul>
      </div>
      {t.decisions.length > 0 && (
        <div>
          <h3 className="font-semibold">oncecall decision log</h3>
          <pre className="overflow-x-auto rounded bg-slate-100 p-2 text-xs">
            {t.decisions.map((d) => JSON.stringify(d)).join("\n")}
          </pre>
        </div>
      )}
    </section>
  );
}
