"use client";

// Only the episode list is filtered in the browser. All results, including the
// interval endpoints, come from cells built by `oncecall site-data`.
import { useEffect, useState } from "react";
import cube from "@/data/cube.json";
import { data } from "@/lib/data";
import { Badge, Card, Container, PageHeader } from "@/components/ui";

type Cell = { n: number; repeated: number; rate: number; low: number; high: number; success: number };
type Group = "a" | "b";
type Filter = "all" | "yes" | "no";
type View = {
  a: string[];
  b: string[] | null;
  group: Group;
  id: string;
  repeated: Filter;
  success: Filter;
  page: number;
};

const cells = cube.cells as Record<string, Cell>;
const PAGE_SIZE = 25;
const keys = ["round", "model", "framework", "failure", "protection", "task"];
const all = cube.dims.map(() => "*");
const initial: View = { a: all, b: null, group: "a", id: "", repeated: "all", success: "all", page: 1 };
const input = "w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal text-ink shadow-sm";
const button = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-ink hover:bg-slate-50 disabled:opacity-50";
const link = "font-semibold text-brand-700 hover:underline";
const labels: Record<string, string> = {
  langgraph: "LangGraph", "openai-agents": "OpenAI Agents", plain: "Plain loop",
  timeout_after_commit: "Timeout after commit", error_500_after_commit: "HTTP 500 after commit",
  model_key: "Model-generated key", none: "No protection", prompt: "Prompt", proxy: "Proxy",
  "claude-haiku-5-5": "Claude Haiku 5.5",
};

function readView(): View {
  const params = new URLSearchParams(location.search);
  const dimensions = (prefix: string) => cube.dims.map((dim, i) => {
    const value = params.get(prefix + keys[i]);
    return value && dim.values.includes(value) ? value : "*";
  });
  const filter = (key: string) => {
    const value = params.get(key);
    return value === "yes" || value === "no" ? value : "all";
  };
  const b = params.get("compare") === "1" ? dimensions("b_") : null;
  const page = Number(params.get("page"));
  return {
    a: dimensions(""), b, group: b && params.get("group") === "b" ? "b" : "a",
    id: (params.get("id") || "").slice(0, 256), repeated: filter("repeated"), success: filter("success"),
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
  };
}

function viewUrl(view: View): string {
  const url = new URL(location.pathname, location.origin);
  const params = url.searchParams;
  const write = (dims: string[], prefix: string) =>
    dims.forEach((value, i) => { if (value !== "*") params.set(prefix + keys[i], value); });
  write(view.a, "");
  if (view.b) {
    params.set("compare", "1");
    write(view.b, "b_");
    if (view.group === "b") params.set("group", "b");
  }
  if (view.id) params.set("id", view.id);
  if (view.repeated !== "all") params.set("repeated", view.repeated);
  if (view.success !== "all") params.set("success", view.success);
  if (view.page > 1) params.set("page", String(view.page));
  return url.href;
}

function matches(filter: Filter, value: boolean) {
  return filter === "all" || (filter === "yes") === value;
}

function pct(value: number) {
  return `${Number((value * 100).toFixed(2))}%`;
}

function GroupPanel({ group, pick, cell, scale, change }: {
  group: Group; pick: string[]; cell?: Cell; scale: number; change: (next: string[]) => void;
}) {
  const name = `Group ${group.toUpperCase()}`;
  const test = (key: string) => group === "a" ? key : `b-${key}`;
  // Position the precomputed endpoints on the same axis in both panels.
  const position = (x: number) => `${100 * x / scale}%`;
  return (
    <Card className="@container min-w-0">
      <fieldset className="min-w-0">
        <legend className="mb-4 flex items-center gap-2 text-lg font-bold text-ink">
          <span aria-hidden="true" className={`h-3 w-3 rounded-sm ${group === "a" ? "bg-brand-600" : "bg-ink"}`} />
          {name}
        </legend>
        <div className="grid gap-3 @sm:grid-cols-2 @2xl:grid-cols-3">
          {cube.dims.map((dim, i) => (
            <label key={dim.label} className="min-w-0 space-y-1 text-sm font-medium text-slate-700">
              <span className="block capitalize">{dim.label}</span>
              <select data-testid={test(`dim-${i}`)} className={input} value={pick[i]}
                onChange={(event) => change(pick.map((v, j) => i === j ? event.target.value : v))}>
                <option value="*">All</option>
                {dim.values.map((v) => (
                  <option key={v} value={v}>{labels[v] ?? v.replaceAll("_", " ")}</option>
                ))}
              </select>
            </label>
          ))}
        </div>
      </fieldset>
      {cell ? (
        <div data-testid={test("cell")} className="mt-5 border-t border-slate-200 pt-4 tabular-nums">
          <dl className="flex flex-wrap justify-between gap-3">
            <div>
              <dt className="text-sm text-slate-600">Scored episodes</dt>
              <dd data-testid={test("cell-n")} className="text-2xl font-bold text-ink">{cell.n}</dd>
            </div>
            <div>
              <dt className="text-sm text-slate-600">Repeated effect</dt>
              <dd data-testid={test("cell-repeated")} className="font-semibold text-repeat">
                <span className="text-2xl font-bold">{cell.repeated}</span> ({pct(cell.rate)})
              </dd>
            </div>
            <div>
              <dt className="text-sm text-slate-600">Benchmark successes</dt>
              <dd data-testid={test("cell-success")} className="text-2xl font-bold text-emerald-800">{cell.success}</dd>
            </div>
          </dl>
          <div className="mt-4 rounded-xl bg-slate-50 p-4">
            <p className="flex flex-wrap justify-between gap-1 text-sm text-slate-700">
              <span>Repeat rate · 95% Wilson interval</span>
              <strong data-testid={test("interval")}>{pct(cell.low)} to {pct(cell.high)}</strong>
            </p>
            <div aria-hidden="true" className="relative my-4 h-1 rounded-full bg-slate-200">
              <span className="absolute -top-0.5 h-2 rounded-full bg-red-300"
                style={{ left: position(cell.low), right: position(scale - cell.high) }} />
              <span className="absolute -top-1.5 size-4 -translate-x-1/2 rounded-full border-2 border-white bg-repeat shadow-sm"
                style={{ left: position(cell.rate) }} />
            </div>
            <div aria-hidden="true" className="flex justify-between font-mono text-xs text-slate-600">
              <span>0%</span><span>{pct(scale)}</span>
            </div>
          </div>
        </div>
      ) : <p data-testid={test("cell-empty")} className="mt-5 text-slate-600">No episodes with these filters.</p>}
    </Card>
  );
}

export default function Explore() {
  const [view, setView] = useState(initial);
  const [ready, setReady] = useState(false);
  const [copy, setCopy] = useState<"idle" | "copied" | "manual">("idle");

  // This page is statically exported. Read the actual host, base path and
  // validated filters after hydration, including on back/forward navigation.
  useEffect(() => {
    function restore() {
      setView(readView());
      setCopy("idle");
      setReady(true);
    }
    restore();
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, []);

  const pick = view.group === "b" && view.b ? view.b : view.a;
  const query = view.id.toLowerCase().trim();
  const shown = cube.episodes.filter((e) =>
    e.dims.every((v, i) => pick[i] === "*" || pick[i] === v) &&
    matches(view.repeated, e.repeated) && matches(view.success, e.success) &&
    e.id.toLowerCase().includes(query));
  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const page = Math.min(view.page, pages);
  const offset = (page - 1) * PAGE_SIZE;
  const href = ready ? viewUrl({ ...view, page }) : "";
  useEffect(() => {
    if (href && href !== location.href) window.history.replaceState(null, "", href);
  }, [href]);

  function update(patch: Partial<View>) {
    setCopy("idle");
    setView((old) => ({ ...old, page: 1, ...patch }));
  }
  const a = cells[view.a.join("|")];
  const b = view.b ? cells[view.b.join("|")] : undefined;
  const scale = [0.01, 0.05, 0.1, 0.25, 0.5, 1].find((x) => x >= (a?.high ?? 0) && x >= (b?.high ?? 0)) ?? 1;

  function compare() {
    if (view.b) update({ b: null, group: "a" });
    else update({ b: view.a.map((v, i) => keys[i] === "protection" ? (v === "proxy" ? "none" : "proxy") : v) });
  }

  return (
    <Container>
      <PageHeader eyebrow="IdempotencyBench · Recorded run" title="Explore the replication"
        lead={<p>Did a retry repeat an action? Compare frameworks, failures and protections in a real model run
          against simulated services. A task can pass the benchmark even if an action happened twice.</p>} />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={compare} aria-pressed={!!view.b}
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700">
            {view.b ? "Close comparison" : "Compare groups"}
          </button>
          <button type="button" onClick={() => update(initial)} className={button}>Reset all</button>
        </div>
        <button type="button" disabled={!ready} className={button} onClick={async () => {
          try {
            await navigator.clipboard.writeText(href);
            setCopy("copied");
          } catch {
            setCopy("manual");
          }
        }}>Copy share link</button>
      </div>
      <div role="status">
        {copy === "copied" && <p className="mb-4 text-sm text-emerald-800">Link copied with filters and page.</p>}
        {copy === "manual" && <input readOnly aria-label="Share link" autoFocus onFocus={(e) => e.target.select()}
          className={`mb-4 ${input}`} value={href} />}
      </div>
      <div className={`grid items-start gap-4 ${view.b ? "lg:grid-cols-2" : ""}`}>
        <GroupPanel group="a" pick={view.a} cell={a} scale={scale} change={(next) => update({ a: next })} />
        {view.b && <GroupPanel group="b" pick={view.b} cell={b} scale={scale} change={(next) => update({ b: next })} />}
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-600">
        The dot marks the observed repeat rate. The bar shows its uncertainty. Each test case ran once with one model.
        {view.b && " Both charts use the same scale. Groups may overlap."}
      </p>
      <section className="mt-9 space-y-4 pb-8" aria-labelledby="episodes-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="episodes-title" className="text-2xl font-bold tracking-tight text-ink">Episodes</h2>
          {view.b && <div role="group" aria-label="Show episodes from" className="flex gap-2">
            {(["a", "b"] as const).map((g) => <button key={g} type="button" className={button}
              aria-pressed={view.group === g} onClick={() => update({ group: g })}>
              {view.group === g ? "Viewing " : "View "}group {g.toUpperCase()}
            </button>)}
          </div>}
          <a data-testid="dataset-link" href={data.project.dataset} className={link}>Open dataset ↗</a>
        </div>
        <p className="text-sm text-slate-600">These filters narrow the list only. Group totals and intervals stay fixed.</p>
        <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-[2fr_1fr_1fr]">
          <label className="min-w-0 space-y-1 text-sm font-medium text-ink">
            Search episode ID
            <input type="search" maxLength={256} placeholder="Full or partial ID" className={input}
              value={view.id} onChange={(event) => update({ id: event.target.value })} />
          </label>
          {(["repeated", "success"] as const).map((key) => (
            <label key={key} className="min-w-0 space-y-1 text-sm font-medium text-ink">
              {key === "repeated" ? "Repeated effect" : "Benchmark success"}
              <select className={input} value={view[key]} onChange={(event) => update({ [key]: event.target.value })}>
                <option value="all">All</option><option value="yes">Yes</option><option value="no">No</option>
              </select>
            </label>
          ))}
        </div>
        <nav aria-label="Episode pages" className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <span role="status" data-testid="page-count" className="tabular-nums text-slate-700">
            {shown.length ? `${offset + 1}–${Math.min(offset + PAGE_SIZE, shown.length)} of ${shown.length} · Page ${page} of ${pages}` : "No matching episodes"}
          </span>
          <div className="flex items-center gap-2">
            <button type="button" className={button} onClick={() => update({ page: page - 1 })} disabled={page === 1}>Previous</button>
            <select aria-label="Go to page" className="rounded-lg border border-slate-300 bg-white px-2 py-2"
              value={page} disabled={pages === 1} onChange={(event) => update({ page: Number(event.target.value) })}>
              {Array.from({ length: pages }, (_, i) => <option value={i + 1} key={i}>{i + 1}</option>)}
            </select>
            <button type="button" className={button} onClick={() => update({ page: page + 1 })} disabled={page === pages}>Next</button>
          </div>
        </nav>
        {shown.length > 0 ? (
          <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
            {shown.slice(offset, offset + PAGE_SIZE).map((episode) => (
              <li key={episode.id} data-testid="episode" className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <code className="min-w-0 flex-1 basis-96 break-all text-xs leading-relaxed text-slate-700">{episode.id}</code>
                <span className="flex flex-wrap gap-2">
                  <Badge tone={episode.repeated ? "repeat" : "neutral"}>{episode.repeated ? "Repeated" : "No repeat"}</Badge>
                  <Badge tone={episode.success ? "once" : "held"}>{episode.success ? "Passed" : "Failed"}</Badge>
                </span>
              </li>
            ))}
          </ul>
        ) : <button type="button" className={button} onClick={() => update({ id: "", repeated: "all", success: "all" })}>Clear list filters</button>}
        <p className="text-sm leading-relaxed text-slate-600">
          Look up an episode ID in the dataset’s <a className={link} href={`${data.project.dataset}/viewer/replication_calls`}>replication_calls</a> configuration
          to inspect its tool calls. The results come from <code className="code-inline">{cube.source}</code>. Unscored episodes · {cube.unscored}.
        </p>
      </section>
    </Container>
  );
}
