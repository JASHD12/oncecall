"use client";

import { useState } from "react";
import type { TraceData } from "@/components/Trace";
import { RunStory } from "@/components/RunStory";

/** The home page's before/after: the same lost answer without and with oncecall. */
export function HeroStory({ without, withOncecall }: { without: TraceData; withOncecall: TraceData }) {
  const [play, setPlay] = useState(0);
  return (
    <div className="rounded-2xl bg-white/5 p-4 ring-1 ring-inset ring-white/10 sm:p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <p className="text-sm text-slate-300">
          <span className="font-semibold text-white">Pay invoice inv-1001.</span> The bank pays; the answer is lost.
        </p>
        <button
          type="button"
          onClick={() => setPlay((p) => p + 1)}
          className="shrink-0 rounded-md px-2 py-1 text-xs font-semibold text-slate-300 ring-1 ring-inset ring-white/20 hover:bg-white/10"
        >
          Replay
        </button>
      </div>
      <div className="grid gap-5 sm:grid-cols-2">
        <RunStory run={without} title="Without protection" playKey={play} testid="hero-without" />
        <RunStory run={withOncecall} title="Through the oncecall proxy" playKey={play} stepMs={650} testid="hero-with" />
      </div>
      <p className="mt-4 text-xs text-slate-400">
        A recorded run of the simulated bank. The count is the bank&apos;s own record, which the agent cannot see.
      </p>
    </div>
  );
}
