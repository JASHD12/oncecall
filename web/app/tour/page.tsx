"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/data";
import { fetchWithin, play, useApi } from "@/lib/api";
import type { TraceData } from "@/components/Trace";
import { Waking } from "@/components/Waking";

// The 60-second demo: three preset runs of the playground, side by side.
const STEPS = [
  {
    title: "1. No protection",
    choice: { scenario: "pay_invoice", fault: "lost_response", offers: "keys", protection: "none" },
    text: "The agent pays an invoice. The payment goes through, but the answer is lost, so the agent tries again.",
  },
  {
    title: "2. With oncecall",
    choice: { scenario: "pay_invoice", fault: "lost_response", offers: "keys", protection: "oncecall" },
    text: "The same failure. oncecall sends the retry with the same idempotency key, so the service recognises it.",
  },
  {
    title: "3. A service with no keys",
    choice: { scenario: "pay_invoice", fault: "lost_response", offers: "neither", protection: "oncecall" },
    text: "The service offers no key and no way to look the payment up. oncecall cannot know, so it holds the call for a person instead of guessing.",
  },
] as const;

// Shown only when the deployment has a live model (docs/COSTS.md caps its spending).
const LIVE_STEP = {
  title: "4. A real model meets a time-out",
  choice: { scenario: "pay_invoice", fault: "timeout_after_commit", offers: "keys", protection: "none", live: true },
  text: "An open model is the agent. The payment goes through but the call times out. Does the model try again?",
};

type Result = TraceData | { error: string };

export default function Tour() {
  const [results, setResults] = useState<(Result | null)[]>([...STEPS, LIVE_STEP].map(() => null));
  const [liveOn, setLiveOn] = useState(false);
  const api = useApi();

  useEffect(() => {
    if (api !== "live") return;
    fetchWithin(`${API_URL}/api/playground/options`)
      .then((r) => r.json())
      .then((o) => setLiveOn(Boolean(o.live)))
      .catch(() => setLiveOn(false));
  }, [api]);

  const steps = liveOn ? [...STEPS, LIVE_STEP] : [...STEPS];

  async function run(i: number) {
    const value: Result = await play(steps[i].choice, api);
    setResults((prev) => prev.map((x, j) => (j === i ? value : x)));
  }

  async function runAll() {
    for (let i = 0; i < STEPS.length; i++) await run(i);
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">The 60-second demo</h1>
      <p>
        Three runs of the same failure: a payment succeeds, but its answer is lost. The count comes from the
        simulated bank&apos;s own record, which the agent cannot see.
      </p>
      <Waking state={api} />
      <button onClick={runAll} className="rounded bg-slate-800 px-3 py-1 text-white">
        Run all three
      </button>
      <div className="grid gap-4 md:grid-cols-3">
        {steps.map((s, i) => {
          const r = results[i];
          return (
            <section key={s.title} data-testid={`step-${i + 1}`} className="space-y-2 rounded border p-3">
              <h2 className="font-semibold">{s.title}</h2>
              <p className="text-sm">{s.text}</p>
              <button onClick={() => run(i)} className="rounded border px-2 py-0.5 text-sm">
                Run
              </button>
              {r && "error" in r && <p role="alert" className="text-sm text-red-700">{r.error}</p>}
              {r && !("error" in r) && (
                <div className="text-sm">
                  <p data-testid="effects" className={r.effects > 1 ? "font-semibold text-red-700" : "font-semibold text-green-700"}>
                    Payments made: {r.effects}
                  </p>
                  {r.recorded && <p data-testid="recorded" className="text-xs text-amber-800">recorded</p>}
                  <p>The agent saw: {r.agent_saw.join("; ") || "nothing (it made no call)"}</p>
                  {r.live && <p>Model: {r.model}; {r.usd} USD.</p>}
                  <Link className="underline" href={`/trace/?id=${r.id}`}>
                    Step by step
                  </Link>
                </div>
              )}
            </section>
          );
        })}
      </div>
      <p className="text-sm">
        Next: <Link className="underline" href="/playground/">try other failures</Link>,{" "}
        <Link className="underline" href="/results/">see the measured results</Link>, or read{" "}
        <Link className="underline" href="/review/">the reviewer&apos;s guide</Link>.
      </p>
    </div>
  );
}
