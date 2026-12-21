"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL, data } from "@/lib/data";
import { type Choice, type Options, fetchWithin, play, recordedOptions, useApi } from "@/lib/api";
import { Trace, type TraceData } from "@/components/Trace";
import { TraceComparison } from "@/components/TraceComparison";
import { Practice } from "@/components/Practice";
import { Waking } from "@/components/Waking";
import { Card, Container, PageHeader } from "@/components/ui";

const FIELDS = ["scenario", "fault", "offers", "protection"] as const;
const QUESTION: Record<(typeof FIELDS)[number], string> = {
  scenario: "What the agent does",
  fault: "What goes wrong",
  offers: "What the service offers",
  protection: "Protection",
};
const labels = data.labels as Record<string, string>;
const L = (field: string, v: string) => field === "protection"
  ? v === "oncecall" ? "With OnceCall" : "Without OnceCall"
  : labels[v] ?? v;
/** The first run should show the problem, so the fault starts at a lost response. */
const START: Record<string, string> = { fault: "lost_response" };

export default function Playground() {
  const [opts, setOpts] = useState<Options | null>(null);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [trace, setTrace] = useState<TraceData | null>(null);
  const [error, setError] = useState<string>("");
  const [live, setLive] = useState(false);
  const [busy, setBusy] = useState(false);
  const api = useApi();
  const useModel = live && api === "live" && !!opts?.live;

  // The choices are known without the API (recorded); a live API adds the live model.
  useEffect(() => {
    recordedOptions().then((o) => {
      setOpts((prev) => prev ?? o);
      setChoice((prev) =>
        Object.keys(prev).length ? prev : Object.fromEntries(FIELDS.map((f) => [f, o[f].includes(START[f]) ? START[f] : o[f][0]])),
      );
    });
  }, []);
  useEffect(() => {
    if (api !== "live") return;
    fetchWithin(`${API_URL}/api/playground/options`)
      .then((r) => r.json())
      .then((o: Options) => setOpts(o))
      .catch(() => undefined);
  }, [api]);

  function clearResult() {
    setTrace(null);
    setError("");
  }

  async function run() {
    if (busy) return;
    clearResult();
    setBusy(true);
    try {
      const r = await play({ ...(choice as Choice), live: useModel }, api);
      if ("error" in r) setError(r.error);
      else setTrace(r);
    } catch {
      setError("Could not load this run. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Container>
      <PageHeader
        eyebrow="Playground"
        title="Break a tool call yourself"
        lead="Choose a failure and see what a retry costs. The simulated service counts the effects. No real money or messages change hands."
      />
      <div className="space-y-6">
        <Waking state={api} />
        {error && (
          <p role="alert" className="rounded-xl bg-repeat-soft px-4 py-3 text-sm text-repeat">
            {error}
          </p>
        )}
        {opts && choice.scenario && (
          <Card>
            <form
              className="grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-5"
              onSubmit={(e) => {
                e.preventDefault();
                run();
              }}
            >
              {FIELDS.map((f) => (
                <label key={f} className="flex min-w-0 flex-col gap-1.5 text-sm font-medium text-heading">
                  {QUESTION[f]}
                  <select
                    name={f}
                    value={choice[f] ?? ""}
                    disabled={busy}
                    onChange={(e) => { clearResult(); setChoice({ ...choice, [f]: e.target.value }); }}
                    className="w-full min-w-0 rounded-lg border border-line-strong bg-card px-3 py-2 text-sm font-normal text-body shadow-sm focus:border-accent"
                  >
                    {opts[f].map((v) => (
                      <option key={v} value={v}>
                        {L(f, v)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <button type="submit" disabled={busy} className="rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-on-accent shadow-sm hover:bg-accent-strong disabled:opacity-60">
                {busy ? "Running…" : "Run"}
              </button>
              {opts.live && api === "live" && (
                <label className="text-sm sm:col-span-2 lg:col-span-5" data-testid="live-switch">
                  <input type="checkbox" checked={live} disabled={busy} onChange={(e) => { clearResult(); setLive(e.target.checked); }} /> Live model{" "}
                  {opts.live_model} ({opts.live_runs_left} runs left today, fixed instruction)
                </label>
              )}
            </form>
            <p className="mt-4 border-t border-line pt-3 text-sm text-muted">
              {useModel
                ? "The model chooses whether to retry. Turn off live mode to compare the scripted recordings."
                : "The scripted agent retries once after an error. Run shows the trace for your selected protection."}
            </p>
          </Card>
        )}
        {choice.scenario && !useModel && (
          <TraceComparison choice={choice as Choice} key={[choice.scenario, choice.fault, choice.offers].join("|")} />
        )}
        {trace && (
          <div className="space-y-3">
            <p className="text-sm text-muted [overflow-wrap:anywhere]">
              Your trace ·{" "}
              <Link className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={`/trace/?id=${trace.id}`}>
                /trace/?id={trace.id}
              </Link>
            </p>
            <Trace t={trace} />
          </div>
        )}
        <div id="practice" className="scroll-mt-20">
          <Practice api={api} />
        </div>
      </div>
    </Container>
  );
}
