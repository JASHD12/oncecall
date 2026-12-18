"use client";

import type { ApiState } from "@/lib/api";

/** Says which runs the page plays: live ones, or recorded ones while the demo wakes. */
export function Waking({ state }: { state: ApiState }) {
  if (state === "live") return null;
  return (
    <p data-testid="api-state" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-held-soft/60 px-4 py-3 text-sm text-amber-900">
      <span aria-hidden="true" className="mt-1 inline-block h-2 w-2 shrink-0 animate-pulse rounded-full bg-amber-500" />
      <span>
        {state === "checking"
          ? "Asking the live demo…"
          : "The live demo is waking (it sleeps when nobody uses it). Until it answers, Run plays recorded runs of the same scripted agent, marked “recorded”; this page switches to live runs by itself."}
      </span>
    </p>
  );
}
