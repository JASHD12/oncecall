"use client";
// The API sleeps when unused (a free Space). Pages that call it check it first, wait a
// few seconds at most, and meanwhile play recorded runs: the scripted playground run for
// every choice, built by `oncecall site-data` with the same function the API runs (T185).
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/data";
import type { TraceData } from "@/components/Trace";

/** How long a page waits for the API before it plays a recorded run. */
export const WAIT_MS = 4000;
/** How often a page asks again while the API is waking. */
export const POLL_MS = 10000;

export type ApiState = "checking" | "live" | "waking";
export type Choice = { scenario: string; fault: string; offers: string; protection: string };
export type Options = Record<"scenario" | "fault" | "offers" | "protection", string[]> & {
  live: boolean;
  live_model: string | null;
  live_runs_left: number;
};
type Recorded = { options: Options; runs: Record<string, TraceData> };

/** fetch() that gives up after `ms` milliseconds. */
export async function fetchWithin(url: string, init: RequestInit = {}, ms = WAIT_MS): Promise<Response> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), ms);
  try {
    return await fetch(url, { ...init, signal: stop.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** "live" once /api/health answers; "waking" while it does not, asking again every POLL_MS. */
export function useApi(): ApiState {
  const [state, setState] = useState<ApiState>("checking");
  useEffect(() => {
    let done = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function probe() {
      const ok = await fetchWithin(`${API_URL}/api/health`).then((r) => r.ok, () => false);
      if (done) return;
      setState(ok ? "live" : "waking");
      if (!ok) timer = setTimeout(probe, POLL_MS);
    }
    probe();
    return () => {
      done = true;
      clearTimeout(timer);
    };
  }, []);
  return state;
}

async function recorded(): Promise<Recorded> {
  return (await import("@/data/recorded.json")).default as unknown as Recorded;
}

export const recordedKey = (c: Choice) => [c.scenario, c.fault, c.offers, c.protection].join("|");

export async function recordedOptions(): Promise<Options> {
  return (await recorded()).options;
}

export async function recordedRun(c: Choice): Promise<TraceData | null> {
  return (await recorded()).runs[recordedKey(c)] ?? null;
}

export async function recordedTrace(id: string): Promise<TraceData | null> {
  return Object.values((await recorded()).runs).find((t) => t.id === id) ?? null;
}

/**
 * Run a choice: live when the API is up, otherwise (or if the call does not get through)
 * the recorded run. A refusal from a live API (a limit, a bad choice) is shown as an error.
 */
export async function play(c: Choice & { live?: boolean }, state: ApiState): Promise<TraceData | { error: string }> {
  if (state === "live") {
    const r = await fetchWithin(
      `${API_URL}/api/playground`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(c) },
      30000,
    ).catch(() => null);
    if (r) {
      const body = await r.json().catch(() => ({}));
      return r.ok ? (body as TraceData) : { error: String(body.detail ?? r.status) };
    }
  }
  if (c.live) return { error: "The live model needs the live demo, which is not answering." };
  return (await recordedRun(c)) ?? { error: "There is no recorded run for that choice." };
}
