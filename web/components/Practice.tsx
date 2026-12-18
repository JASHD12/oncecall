"use client";

import { useState } from "react";
import { API_URL } from "@/lib/data";
import type { ApiState } from "@/lib/api";

type Made = {
  sandbox: string;
  path: string;
  services: Record<string, string>;
  modes: string[];
  limits: { idle_minutes: number; requests: number };
};

// A practice sandbox: the simulated services as MCP servers, for `oncecall check`
// or your own agent. Nothing real happens; nothing about the visitor is stored.
export function Practice({ api }: { api: ApiState }) {
  const [made, setMade] = useState<Made | null>(null);
  const [service, setService] = useState("payments");
  const [mode, setMode] = useState("keys");
  const [error, setError] = useState("");

  async function create() {
    setError("");
    const r = await fetch(`${API_URL}/api/practice`, { method: "POST" });
    const body = await r.json();
    if (!r.ok) {
      setError(String(body.detail ?? r.status));
      return;
    }
    setMade(body as Made);
  }

  const origin = API_URL || (typeof window === "undefined" ? "" : window.location.origin);
  const url = made ? origin + made.path.replace("{service}", service).replace("{mode}", mode) : "";
  const command = made ? `oncecall check --url ${url} --preset ${made.services[service]}` : "";

  return (
    <section className="space-y-2 border-t pt-4">
      <h2 className="text-xl font-semibold">Practice server</h2>
      <p className="text-sm">
        Your own simulated services as MCP servers, for 30 minutes without use. Point{" "}
        <code>oncecall check</code> or your own agent at them. Every effect is simulated.
      </p>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {!made && api !== "live" && (
        <p className="text-sm text-slate-600">A sandbox needs the live demo; this button appears when it answers.</p>
      )}
      {!made && api === "live" && (
        <button data-testid="practice-new" onClick={create} className="rounded bg-slate-800 px-3 py-1 text-white">
          Make a practice sandbox
        </button>
      )}
      {made && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-4 text-sm">
            <label>
              service{" "}
              <select value={service} onChange={(e) => setService(e.target.value)} className="border">
                {Object.keys(made.services).map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
            <label>
              mode{" "}
              <select value={mode} onChange={(e) => setMode(e.target.value)} className="border">
                {made.modes.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
          </div>
          <p className="text-sm">Run this where oncecall is installed (see the README):</p>
          <pre data-testid="practice-command" className="overflow-x-auto bg-slate-100 p-2 text-sm">{command}</pre>
          <p className="text-xs text-slate-600">
            Limits: {made.limits.requests} requests per sandbox; it ends after{" "}
            {made.limits.idle_minutes} minutes without a call, and on any restart of the demo.
          </p>
        </div>
      )}
    </section>
  );
}
