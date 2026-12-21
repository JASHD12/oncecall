"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { API_URL } from "@/lib/data";
import { fetchWithin, recordedTrace } from "@/lib/api";
import { Trace, type TraceData } from "@/components/Trace";
import { Container, PageHeader } from "@/components/ui";

const examples = [
  ["rec-pay_invoice-lost_response-keys-none", "Duplicate payment"],
  ["rec-pay_invoice-lost_response-keys-oncecall", "Confirmed with a key"],
  ["rec-pay_invoice-lost_response-neither-oncecall", "Held for review"],
];

async function loadTrace(id: string): Promise<TraceData | null> {
  if (id.startsWith("rec-")) return recordedTrace(id);
  if (!/^[\w-]+$/.test(id)) return null;
  const response = await fetchWithin(`${API_URL}/api/traces/${encodeURIComponent(id)}`);
  if (!response.ok) return null;
  const run = await response.json();
  return run?.id === id && Array.isArray(run.steps) ? run : null;
}

function Run({ id, step }: { id: string; step: number }) {
  const [trace, setTrace] = useState<TraceData | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    let cancelled = false;
    async function read() {
      const requested = await loadTrace(id).catch(() => null);
      const run = requested ?? await recordedTrace(examples[0][0]).catch(() => null);
      if (!cancelled) {
        setTrace(run);
        setError(!run);
      }
    }
    read();
    return () => { cancelled = true; };
  }, [id]);
  const fallback = trace && trace.id !== id;
  return (
    <div className="space-y-5">
      <nav aria-label="Recorded examples" className="flex flex-wrap items-center gap-2">
        <span className="mr-2 text-sm font-semibold text-muted">Recorded examples</span>
        {examples.map(([key, title]) => (
          <Link key={key} href={`/trace/?id=${key}`} aria-current={trace?.id === key ? "page" : undefined}
            className="rounded-full border border-line-strong bg-card px-4 py-2 text-sm font-semibold text-body hover:border-accent aria-[current=page]:border-accent aria-[current=page]:bg-accent aria-[current=page]:text-on-accent">
            {title}
          </Link>
        ))}
      </nav>
      {fallback && (
        <p role="alert" className="rounded-xl border border-held-line bg-held-soft p-4 text-sm text-held">
          That run is unavailable. It may have expired or the demo may be waking. Showing a recorded duplicate payment instead.
        </p>
      )}
      {error ? <p role="alert">Could not load a trace. Refresh to try again.</p>
        : trace ? <Trace t={trace} initialStep={fallback ? 1 : step} />
        : <p role="status">Loading trace…</p>}
      <p className="text-sm text-muted">Links to runs of the live model can expire. Download the JSON to keep a copy.{" "}
        <Link href="/playground/" className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current">Try another failure →</Link>
      </p>
    </div>
  );
}

function Viewer() {
  const params = useSearchParams();
  const id = params.get("id") || examples[0][0];
  const step = Number(params.get("step") || "1");
  return <Run key={`${id}:${step}`} id={id} step={step} />;
}

export default function TracePage() {
  return (
    <Container>
      <PageHeader eyebrow="Trace" title="One run, step by step"
        lead="Follow the request from agent to service. Compare the proxy’s decision with the effects the service actually recorded." />
      <Suspense fallback={<p role="status">Loading trace…</p>}><Viewer /></Suspense>
    </Container>
  );
}
