"use client";

import type { ApiState } from "@/lib/api";

/** Says which runs the page plays: live ones, or recorded ones while the demo wakes. */
export function Waking({ state }: { state: ApiState }) {
  if (state === "live") return null;
  return (
    <p data-testid="api-state" className="rounded border border-amber-300 bg-amber-50 p-2 text-sm">
      {state === "checking"
        ? "Asking the live demo…"
        : "The live demo is waking (it sleeps when nobody uses it). Until it answers, Run plays recorded runs of the same scripted agent, marked “recorded”; this page switches to live runs by itself."}
    </p>
  );
}
