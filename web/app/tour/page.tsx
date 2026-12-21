"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { API_URL } from "@/lib/data";
import { fetchWithin, play, useApi } from "@/lib/api";
import type { TraceData } from "@/components/Trace";
import { outcome, OUTCOMES } from "@/components/TraceEvents";
import { RunStory, paymentTone } from "@/components/RunStory";
import { Waking } from "@/components/Waking";
import { Badge, Container, PageHeader } from "@/components/ui";

// The 60-second demo (T198): three preset runs of the playground, side by side. They
// play by themselves once the page knows whether the live demo answers: recorded runs
// while it wakes, live runs once it does.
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
  const [plays, setPlays] = useState<number[]>([0, 0, 0, 0]);
  const [liveOn, setLiveOn] = useState(false);
  const api = useApi();
  const generation = useRef(0);
  const playedWith = useRef<string | null>(null);

  useEffect(() => {
    if (api !== "live") return;
    fetchWithin(`${API_URL}/api/playground/options`)
      .then((r) => r.json())
      .then((o) => setLiveOn(Boolean(o.live)))
      .catch(() => setLiveOn(false));
  }, [api]);

  const steps = liveOn ? [...STEPS, LIVE_STEP] : [...STEPS];

  function show(i: number, value: Result) {
    setResults((prev) => prev.map((x, j) => (j === i ? value : x)));
    setPlays((prev) => prev.map((x, j) => (j === i ? x + 1 : x)));
  }

  async function run(i: number) {
    show(i, await play(steps[i].choice, api));
  }

  async function runAll() {
    const mine = ++generation.current;
    for (let i = 0; i < STEPS.length; i++) {
      const value = await play(STEPS[i].choice, api);
      if (mine !== generation.current) return; // a newer "Run all three" took over
      show(i, value);
    }
  }

  // Play by itself: once the API state is known, and again when a waking API answers.
  useEffect(() => {
    if (api === "checking" || playedWith.current === api) return;
    if (playedWith.current === "live") return;
    playedWith.current = api;
    runAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);

  return (
    <Container>
      <PageHeader
        eyebrow="Demo"
        title="The 60-second demo"
        lead="Three runs of the same failure: a payment succeeds, but its answer is lost. The count comes from the simulated bank's own record, which the agent cannot see."
      />
      <div className="space-y-4">
        <Waking state={api} />
        <div className="flex flex-wrap items-center gap-3">
          <button onClick={runAll} className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-on-accent shadow-sm hover:bg-accent-strong">
            Run all three
          </button>
          <span className="text-sm text-muted">The runs play by themselves; run them again at any time.</span>
        </div>
        <div className={`grid gap-4 ${steps.length > 3 ? "md:grid-cols-2 xl:grid-cols-4" : "lg:grid-cols-3"}`}>
          {steps.map((s, i) => {
            const r = results[i];
            return (
              <section key={s.title} data-testid={`step-${i + 1}`} className="flex flex-col gap-3 rounded-2xl bg-ink p-5 text-slate-100 shadow-sm">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="font-semibold text-white">{s.title}</h2>
                  <button onClick={() => run(i)} className="shrink-0 rounded-md px-2 py-0.5 text-xs font-semibold text-slate-300 ring-1 ring-inset ring-white/20 hover:bg-white/10">
                    Run
                  </button>
                </div>
                <p className="text-sm leading-relaxed text-slate-300">{s.text}</p>
                {!r && <p className="text-sm text-slate-300">Waiting to play…</p>}
                {r && "error" in r && (
                  <p role="alert" className="text-sm text-red-300">
                    {r.error}
                  </p>
                )}
                {r && !("error" in r) && (
                  <div className="flex flex-1 flex-col justify-between gap-3">
                    <RunStory run={r} playKey={plays[i]} showCount={false} stepMs={500} />
                    <div className="space-y-2">
                      <p
                        data-testid="effects"
                        data-state={outcome(r)}
                        className={`rise rounded-xl px-4 py-3 text-lg font-bold ring-1 ring-inset ${paymentTone(r)}`}
                        style={{ animationDelay: `${r.steps.length * 500}ms` }}
                      >
                        Payments made: {r.effects}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Badge tone={outcome(r) === "repeated" ? "repeat" : outcome(r) === "confirmed" ? "once" : "held"}>
                          {OUTCOMES[outcome(r)].title}
                        </Badge>
                        {r.recorded && (
                          <span data-testid="recorded">
                            <Badge tone="held">recorded</Badge>
                          </span>
                        )}
                        {r.live && (
                          <Badge tone="brand">
                            Model: {r.model}; {r.usd} USD
                          </Badge>
                        )}
                      </div>
                      <p className="text-xs text-slate-400">The agent saw: {r.agent_saw.join("; ") || "nothing (it made no call)"}</p>
                      <Link className="text-sm font-semibold text-brand-200 hover:underline" href={`/trace/?id=${r.id}`}>
                        Step by step
                      </Link>
                    </div>
                  </div>
                )}
              </section>
            );
          })}
        </div>
        <p className="pt-4 text-sm text-muted">
          Next:{" "}
          <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/playground/">
            try other failures
          </Link>
          ,{" "}
          <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/results/">
            see the measured results
          </Link>
          , or take{" "}
          <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href="/review/">
            the engineering tour
          </Link>
          .
        </p>
      </div>
    </Container>
  );
}
