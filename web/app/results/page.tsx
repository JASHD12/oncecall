import { API_URL, data } from "@/lib/data";

export default function Results() {
  const a = data.audit;
  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-semibold">Results</h1>
      <section>
        <h2 className="text-xl font-semibold">MCP server audit ({a.round}, {a.date})</h2>
        <p data-testid="audit-summary">
          {a.summary.targets} servers, {a.summary.cases} write-tool cases: {a.summary["false hint"]} with a
          false hint, {a.summary["repeats, no claim"]} repeated without claiming to be safe,{" "}
          {a.summary.safe} safe.
        </p>
        <table className="mt-2 text-sm">
          <thead><tr><th className="pr-4 text-left">Server</th><th className="pr-4 text-left">Version</th><th className="text-left">Case that repeated</th></tr></thead>
          <tbody>
            {a.repeated.map((r, i) => (
              <tr key={i}><td className="pr-4">{r.server}</td><td className="pr-4">{r.version}</td><td>{r.case}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2 className="text-xl font-semibold">Agent frameworks ({data.frameworks.date})</h2>
        <p>{data.frameworks.cases} cases; the effect happened more than once in {data.frameworks.repeated}.</p>
        <table className="mt-2 text-sm">
          <thead><tr><th className="pr-4 text-left">Framework</th><th className="pr-4 text-left">Option</th><th className="pr-4 text-left">Fault</th><th className="text-left">Effects</th></tr></thead>
          <tbody>
            {data.frameworks.rows.filter((r) => r.effects > 1).map((r, i) => (
              <tr key={i}><td className="pr-4">{r.framework}</td><td className="pr-4">{r.option}</td><td className="pr-4">{r.fault}</td><td>{r.effects}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2 className="text-xl font-semibold">Protection libraries</h2>
        {!data.libraries.named && (
          <p className="text-sm">Library names are withheld until their maintainers have had time to respond.</p>
        )}
        <table className="mt-2 text-sm">
          <thead><tr><th className="pr-4 text-left">Library</th><th className="pr-4 text-left">Setting</th><th className="pr-4 text-left">Case</th><th className="pr-4 text-left">Effects</th><th className="text-left">Verdict</th></tr></thead>
          <tbody>
            {data.libraries.rows.map((r, i) => (
              <tr key={i}><td className="pr-4">{r.library}</td><td className="pr-4">{r.setting}</td><td className="pr-4">{r.case}</td><td className="pr-4">{r.effects}</td><td>{r.verdict}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2 className="text-xl font-semibold">Proxy overhead</h2>
        <p>
          Median over {data.overhead.calls} calls on {data.overhead.machine}: direct {data.overhead.direct_median_ms} ms,
          through the proxy {data.overhead.proxied_new_median_ms} ms (a replayed call {data.overhead.proxied_replay_median_ms} ms).
        </p>
      </section>
      <section>
        <h2 className="text-xl font-semibold">Replication on IdempotencyBench</h2>
        <p data-testid="replication">
          Claude Haiku 5.5 through {data.replication.adapters} agent frameworks, {data.replication.scored} episodes:
          the effect repeated in {data.replication.repeated}; without any protection in{" "}
          {data.replication.repeated_without_protection} of {data.replication.without_protection}. The model
          checked the benchmark&apos;s list of effects before retrying, so there was almost nothing for a protection
          to prevent. Cost {data.replication.usd} USD. Data: <code>{data.replication.source}</code>; report:{" "}
          <code>docs/REPLICATION.md</code>.
        </p>
      </section>
      <section data-testid="downloads">
        <h2 className="text-xl font-semibold">Download the data</h2>
        <ul className="list-disc pl-6">
          {Object.keys(data.sources).map((name) => (
            <li key={name}>
              <a className="underline" href={`${API_URL}/api/results/${name}`}>{name} (JSON)</a>
            </li>
          ))}
        </ul>
        <p className="text-sm">Every playground run has a trace at <code>/api/traces/&lt;id&gt;</code>.</p>
        {data.project.dataset && (
          <p className="text-sm">
            The same results as a{" "}
            <a className="underline" data-testid="dataset-link" href={data.project.dataset}>dataset on the Hugging Face Hub</a>.
          </p>
        )}
        <p data-testid="licence" className="text-sm">{data.licence}</p>
      </section>
      <p className="text-xs">Sources: {Object.values(data.sources).join(", ")}.</p>
    </div>
  );
}
