import Link from "next/link";
import { data } from "@/lib/data";

export default function Home() {
  const a = data.audit.summary;
  const f = data.frameworks;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Does a retried tool call repeat its side effect?</h1>
      <p>
        An AI agent calls a tool, for example &quot;send this payment&quot;. The answer gets lost, so the
        agent tries again. Did the payment go out once or twice? oncecall checks this, and offers a small
        reference layer that keeps such calls to one effect where the service makes that possible.
      </p>
      <ul data-testid="headline" className="list-disc pl-6">
        <li>
          Audit of {a.targets} MCP servers: {a["repeats, no claim"]} of {a.cases} write-tool cases repeated
          the effect on a retry; {a["false hint"]} claimed to be safe and were not.
        </li>
        <li>
          Agent frameworks: {f.repeated} of {f.cases} cases repeated the effect.
        </li>
        <li>
          The proxy adds about {data.overhead.added_median_ms} ms per call (median, {data.overhead.calls} calls).
        </li>
        <li>
          IdempotencyBench with a real model: {data.replication.repeated} repeated effect in{" "}
          {data.replication.episodes} episodes ({data.replication.adapters} agent frameworks).
        </li>
      </ul>
      <p>
        <Link href="/tour/" data-testid="start-tour" className="inline-block rounded bg-slate-800 px-4 py-2 text-white">
          Run the 60-second demo
        </Link>
      </p>
      <p>
        <Link className="underline" href="/results/">See all results</Link>,{" "}
        <Link className="underline" href="/playground/">try a failure yourself</Link>, or read{" "}
        <Link className="underline" href="/review/">the reviewer&apos;s guide</Link>.
      </p>
    </div>
  );
}
