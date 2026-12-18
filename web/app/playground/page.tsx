"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL, data } from "@/lib/data";
import { type Choice, type Options, fetchWithin, play, recordedOptions, useApi } from "@/lib/api";
import { Trace, type TraceData } from "@/components/Trace";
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
/** A choice in plain words; protection values ("none", "oncecall") are words already. */
const L = (field: string, v: string) => (field === "protection" ? v : (labels[v] ?? v));
/** The first run should show the problem, so the fault starts at a lost response. */
const START: Record<string, string> = { fault: "lost_response" };

export default function Playground() {
  const [opts, setOpts] = useState<Options | null>(null);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [trace, setTrace] = useState<TraceData | null>(null);
  const [error, setError] = useState<string>("");
  const [live, setLive] = useState(false);
  const api = useApi();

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

  async function run() {
    setError("");
    const r = await play({ ...(choice as Choice), live: live && api === "live" }, api);
    if ("error" in r) {
      setError(r.error);
      return;
    }
    setTrace(r);
  }

  return (
    <Container>
      <PageHeader
        eyebrow="Playground"
        title="Break a tool call yourself"
        lead="Pick a failure and a protection. A scripted agent (no language model) calls the tool and retries once; the count comes from the simulated service's own record."
      />
      <div className="space-y-6">
        <Waking state={api} />
        {error && (
          <p role="alert" className="rounded-xl bg-repeat-soft px-4 py-3 text-sm text-repeat">
            {error}
          </p>
        )}
        {opts && (
          <Card>
            <form
              className="grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-5"
              onSubmit={(e) => {
                e.preventDefault();
                run();
              }}
            >
              {FIELDS.map((f) => (
                <label key={f} className="flex min-w-0 flex-col gap-1.5 text-sm font-medium text-ink">
                  {QUESTION[f]}
                  <select
                    name={f}
                    value={choice[f] ?? ""}
                    onChange={(e) => setChoice({ ...choice, [f]: e.target.value })}
                    className="w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal text-slate-800 shadow-sm focus:border-brand-500"
                  >
                    {opts[f].map((v) => (
                      <option key={v} value={v}>
                        {L(f, v)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <button type="submit" className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700">
                Run
              </button>
              {opts.live && api === "live" && (
                <label className="text-sm sm:col-span-2 lg:col-span-5" data-testid="live-switch">
                  <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> Live model{" "}
                  {opts.live_model} ({opts.live_runs_left} runs left today; the instruction is fixed)
                </label>
              )}
            </form>
          </Card>
        )}
        {trace && (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">
              Link to this run:{" "}
              <Link className="font-semibold text-brand-600 hover:underline" href={`/trace/?id=${trace.id}`}>
                /trace/?id={trace.id}
              </Link>
            </p>
            <Trace t={trace} />
          </div>
        )}
        <Practice api={api} />
      </div>
    </Container>
  );
}
