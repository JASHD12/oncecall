"use client";

import { useState } from "react";

// Paths are relative to the Python package and test suite in the public repository.
const parts = {
  agent: {
    label: "Agent",
    action: "Request payment",
    icon: "M12 3v3M5 6h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Zm3 6h.1m7.9 0h.1M9 16h6",
    detail: "The agent asks to pay an invoice. If the reply disappears, a blind retry can pay it twice. The simulator lets a careful client reuse a key or check the outcome before trying again.",
    source: "check/clients.py",
    test: "test_world_m1.py",
  },
  proxy: {
    label: "oncecall proxy",
    action: "Decide whether to send",
    icon: "M12 2 3 6v5c0 5 4 9 9 11 5-2 9-6 9-11V6l-9-4Zm-4 10 3 3 5-6",
    detail: "In enforce mode, the proxy claims a configured write and records that it may be sent before forwarding it. A retry can get a saved answer. If the outcome is uncertain and the service offers no safe way to check, the proxy holds the call for review.",
    source: "proxy/server.py",
    test: "test_proxy.py",
  },
  server: {
    label: "MCP server",
    action: "Run the tool",
    icon: "M3 4h18v6H3zM3 14h18v6H3zM7 7h1m-1 10h1",
    detail: "The test server exposes the payment tool over the Model Context Protocol (MCP). A fresh request ID identifies a new message. It cannot tell the service whether the user meant to make a second payment.",
    source: "world/mcp_server.py",
    test: "test_world_mcp.py",
  },
  service: {
    label: "Service",
    action: "Record the effect",
    icon: "M3 5h18v14H3zM3 10h18M7 15h3",
    detail: "The simulated service can honour an idempotency key, support a lookup or offer neither. Its private record tells the experiment how many payments went through, even if the agent never received a reply.",
    source: "world/services.py",
    test: "test_world_m1.py",
  },
  store: {
    label: "Operation store",
    action: "SQLite or Postgres",
    icon: "M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0",
    detail: "The store gives a single caller the initial claim on an operation. Atomic version checks keep concurrent workers from overwriting each other’s decisions. A stored claim alone cannot prove that the payment succeeded.",
    source: "core/store.py",
    test: "test_core.py",
  },
  log: {
    label: "Decision log",
    action: "Verify the chain",
    icon: "M5 3h10l4 4v14H5zM9 9h3m-3 4h6m-6 4h4",
    detail: "Each log entry includes the hash of the previous entry. Verification can detect a changed record in the chain. The log describes what the proxy decided, while the service keeps the record of actual payments.",
    source: "core/log.py",
    test: "test_core.py",
  },
  checker: {
    label: "Retry checker",
    action: "Test a write in isolation",
    icon: "M4 10a6 6 0 1 0 12 0 6 6 0 1 0-12 0Zm10 5 6 6M8 10l2 2 3-4",
    detail: "In a separate test, the checker treats the first reply as lost and repeats the call. A configured probe reads state before the write, after it and after the retry. Without a probe, the checker cannot establish safety.",
    source: "check/mcp_check.py",
    test: "test_mcp_check.py",
  },
};

type Part = keyof typeof parts;
const flow: Part[] = ["agent", "proxy", "server", "service"];

export function Architecture({ repository }: { repository: string }) {
  const [selected, setSelected] = useState<Part>("proxy");
  const current = parts[selected];
  const base = `${repository}/blob/main`;

  function node(id: Part) {
    const part = parts[id];
    const active = selected === id;
    return (
      <button
        type="button"
        aria-pressed={active}
        aria-controls="component-detail"
        onClick={() => setSelected(id)}
        className={`flex h-full w-full cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-left transition-colors md:flex-col md:gap-2 md:text-center md:py-4 ${
          active
            ? "border-accent bg-accent text-on-accent shadow-md ring-2 ring-accent-line ring-offset-2 ring-offset-card"
            : "border-line bg-card text-heading shadow-sm hover:border-accent hover:bg-accent-soft"
        }`}
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
          strokeLinecap="round" strokeLinejoin="round" className={`size-6 shrink-0 ${active ? "text-on-accent" : "text-link"}`}>
          <path d={part.icon} />
        </svg>
        <span>
          <span className="block text-sm font-bold">{part.label}</span>
          <span className={`mt-0.5 block text-xs leading-5 ${active ? "text-on-accent" : "text-muted"}`}>{part.action}</span>
        </span>
      </button>
    );
  }

  return (
    <div data-testid="architecture" className="rounded-2xl border border-line bg-card shadow-sm">
      <div role="group" aria-label="Select a system component" className="rounded-t-2xl bg-subtle p-4 sm:p-6">
        <p className="mb-3 text-xs font-bold uppercase tracking-wider text-muted">Payment request</p>
        <div className="grid gap-5 md:grid-cols-4 md:gap-10">
          {flow.map((id, i) => (
            <div className="relative min-w-0" key={id}>
              {node(id)}
              {i < flow.length - 1 && (
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                  className="absolute left-1/2 top-full size-5 -translate-x-1/2 rotate-90 md:size-6 text-muted md:left-full md:top-1/2 md:ml-2 md:translate-x-0 md:-translate-y-1/2 md:rotate-0">
                  <path d="M3 12h18m-6-6 6 6-6 6" />
                </svg>
              )}
            </div>
          ))}
        </div>
        <div className="mt-6 grid gap-5 md:grid-cols-2 md:gap-10">
          <div className="flex flex-col border-t border-line pt-4">
            <p className="mb-3 text-xs font-bold uppercase tracking-wider text-muted">Proxy state</p>
            <div className="grid grow grid-cols-2 gap-3 md:gap-10">{node("store")}{node("log")}</div>
          </div>
          <div className="flex flex-col border-t border-dashed border-line-strong pt-4">
            <p className="mb-3 text-xs font-bold uppercase tracking-wider text-muted">Separate test of the server</p>
            <div className="grow">{node("checker")}</div>
          </div>
        </div>
      </div>
      <div id="component-detail" aria-live="polite" aria-atomic="true"
        className="border-t border-line p-5 sm:p-6">
        <h3 className="text-lg font-bold text-heading">{current.label}</h3>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-body sm:text-base">{current.detail}</p>
        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-3 text-sm font-semibold text-link">
          <a className="hover:underline" href={`${base}/src/oncecall/${current.source}`}>
            Source <span className="font-mono text-xs [overflow-wrap:anywhere]">{current.source}</span>
          </a>
          <a className="hover:underline" href={`${base}/tests/${current.test}`}>
            Tests <span className="font-mono text-xs [overflow-wrap:anywhere]">{current.test}</span>
          </a>
        </div>
      </div>
    </div>
  );
}
