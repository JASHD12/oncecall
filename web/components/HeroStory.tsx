"use client";

import Link from "next/link";
import { useState } from "react";
import type { TraceData } from "@/components/Trace";
import { paymentTone } from "@/components/RunStory";
import { outcome, OUTCOMES } from "@/components/TraceEvents";

/** Both paths come from the same recorded failure. The bank's record is hidden from the agent. */
export function HeroStory({ without, withOncecall }: { without: TraceData; withOncecall: TraceData }) {
  const [play, setPlay] = useState(0);
  return (
    <section aria-label="Recorded payment comparison" className="rounded-2xl bg-white/5 p-3 ring-1 ring-inset ring-white/15 sm:p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <p className="text-sm text-slate-300">
          <span className="block font-semibold text-white">Simulated bank</span>
          Recorded invoice · {without.ground_truth[0].reference}
        </p>
        <button type="button" onClick={() => setPlay(p => p + 1)}
          className="shrink-0 rounded-lg px-3 py-2.5 text-sm font-semibold text-white ring-1 ring-inset ring-white/25 hover:bg-white/10">
          <span aria-hidden="true">↻ </span>Replay
        </button>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:gap-4">
        {[without, withOncecall].map(run => (
          <Link key={run.id} href={`/trace/?id=${run.id}`} className="group flex min-w-0 flex-col rounded-xl bg-ink/60 p-2 ring-1 ring-white/10 transition hover:ring-brand-200 sm:p-3">
            <h2 className="text-sm font-bold text-white sm:text-base">{run === without ? "Direct retry" : "With proxy"}</h2>
            <ol key={play} className="my-4 flex-1 space-y-4 border-l border-white/20 pl-3 sm:pl-4">
              {run.steps.map((s, i) => (
                <li key={i} style={{animationDelay: `${i * 560}ms`}} className="rise relative text-xs leading-5 text-slate-200 sm:text-sm">
                  <span className="absolute -left-[16.5px] top-1.5 size-2 rounded-full bg-brand-200 ring-4 ring-[#13192c] sm:-left-[20.5px]" />
                  {s.actor === "agent" ? (s.attempt === 1 ? "Send payment" : "Retry payment")
                    : s.event === "failed" ? "Paid, reply lost" : s.effects_now ? "Paid again" : "Retry recognised"}
                </li>
              ))}
            </ol>
            <div data-testid={run === without ? "hero-without" : "hero-with"} className={`rounded-lg px-2 py-2 text-xs font-semibold ring-1 ring-inset sm:px-3 sm:text-sm ${paymentTone(run)}`}>
              <span className="block text-lg font-bold sm:text-2xl">{run.effects} {run.effects === 1 ? "payment" : "payments"}</span>
              {OUTCOMES[outcome(run)].title}
            </div>
            <span className="mt-3 block text-xs font-semibold text-brand-200 group-hover:underline sm:text-sm">Inspect trace →</span>
          </Link>
        ))}
      </div>
      <p className="mt-3 text-xs leading-5 text-slate-300">The bank records the payments. The agent only sees the replies.</p>
    </section>
  );
}
