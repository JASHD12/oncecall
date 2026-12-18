"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/data";
import { type Choice, type Options, fetchWithin, play, recordedOptions, useApi } from "@/lib/api";
import { Trace, type TraceData } from "@/components/Trace";
import { Practice } from "@/components/Practice";
import { Waking } from "@/components/Waking";

const FIELDS = ["scenario", "fault", "offers", "protection"] as const;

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
      setChoice((prev) => (Object.keys(prev).length ? prev : Object.fromEntries(FIELDS.map((f) => [f, o[f][0]]))));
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
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Playground</h1>
      <p>Pick a failure and a protection. A scripted agent (no language model) calls the tool and retries once.</p>
      <Waking state={api} />
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {opts && (
        <form className="flex flex-wrap gap-4" onSubmit={(e) => { e.preventDefault(); run(); }}>
          {FIELDS.map((f) => (
            <label key={f} className="text-sm">
              {f}{" "}
              <select name={f} value={choice[f] ?? ""} onChange={(e) => setChoice({ ...choice, [f]: e.target.value })} className="border">
                {opts[f].map((v) => <option key={v} value={v}>{v}</option>)}
              </select>
            </label>
          ))}
          {opts.live && api === "live" && (
            <label className="text-sm" data-testid="live-switch">
              <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> Live model{" "}
              {opts.live_model} ({opts.live_runs_left} runs left today; the instruction is fixed)
            </label>
          )}
          <button type="submit" className="rounded bg-slate-800 px-3 py-1 text-white">Run</button>
        </form>
      )}
      {trace && (
        <>
          <p className="text-sm">
            Link to this run: <Link className="underline" href={`/trace/?id=${trace.id}`}>/trace/?id={trace.id}</Link>
          </p>
          <Trace t={trace} />
        </>
      )}
      <Practice api={api} />
    </div>
  );
}
