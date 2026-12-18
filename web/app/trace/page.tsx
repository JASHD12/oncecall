"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { API_URL } from "@/lib/data";
import { fetchWithin, recordedTrace } from "@/lib/api";
import { Trace, type TraceData } from "@/components/Trace";
import { Container, PageHeader } from "@/components/ui";

function Viewer() {
  const id = useSearchParams().get("id");
  const [t, setT] = useState<TraceData | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!id) return;
    if (id.startsWith("rec-")) {
      recordedTrace(id).then((r) => (r ? setT(r) : setError("No recorded run with that id.")));
      return;
    }
    fetchWithin(`${API_URL}/api/traces/${encodeURIComponent(id)}`, {}, 15000)
      .then(async (r) => (r.ok ? setT(await r.json()) : setError("No run with that id.")))
      .catch(() => setError("The live demo is not answering (it may be waking); try again in a minute."));
  }, [id]);
  if (!id) return <p>Open a run from the playground to see its trace.</p>;
  if (error) return <p role="alert">{error}</p>;
  return t ? <Trace t={t} /> : <p>Loading…</p>;
}

export default function TracePage() {
  return (
    <Container>
      <PageHeader
        eyebrow="Trace"
        title="One run, step by step"
        lead="Runs are kept until the demo restarts (its disk is not persistent), so a shared link can stop working."
      />
      <Suspense fallback={<p>Loading…</p>}>
        <Viewer />
      </Suspense>
    </Container>
  );
}
