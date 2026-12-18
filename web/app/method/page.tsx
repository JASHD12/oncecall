import { data } from "@/lib/data";

export default function Method() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Method and limits</h1>
      <h2 className="text-xl font-semibold">How a case is run</h2>
      <p>
        Each case calls one write tool through a fault proxy. The proxy lets the call through and then
        breaks the answer: it loses the response, times out after the service committed, or returns an
        error after the commit. The caller retries once. Afterwards a separate read of the service&apos;s
        own state counts how many times the action really happened. One effect is safe; two is a repeat.
      </p>
      <h2 className="text-xl font-semibold">What oncecall can and cannot promise</h2>
      <ul className="list-disc pl-6">
        <li>If the service accepts an idempotency key, a retry reuses the key and the service does the action once.</li>
        <li>If the service lets you read back whether the action happened, oncecall checks before retrying.</li>
        <li>If the service offers neither, oncecall cannot know. It holds the call and asks, instead of guessing.</li>
        <li>A duplicated delivery is only safe with keys; read-back cannot tell two deliveries apart.</li>
      </ul>
      <h2 className="text-xl font-semibold">Limits</h2>
      <ul className="list-disc pl-6">
        <li>The audit runs each server against a local back end, not against real accounts.</li>
        <li>The playground uses a scripted agent and a simulated service, not a language model.</li>
        <li>Counts are for the versions named in the results; newer versions may behave differently.</li>
      </ul>
      <h2 id="neighbours" className="text-xl font-semibold">What each tool checks</h2>
      <p>
        Other tools look at the same problem from other sides. Each cell comes from the tool&apos;s own files or a
        run, noted in <code>docs/SOURCES.md</code>.
      </p>
      <div className="overflow-x-auto">
        <table className="text-sm" data-testid="neighbours">
          <thead>
            <tr>
              {data.neighbours.columns.map((c) => (
                <th key={c} className="border px-2 py-1 text-left align-top">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.neighbours.rows.map((r) => (
              <tr key={r.name}>
                <td className="border px-2 py-1 align-top font-semibold">
                  {r.link ? <a className="underline" href={r.link}>{r.name}</a> : r.name}
                </td>
                {[r.tests, r.state, r.faults, r.ci, r.safe, r.licence].map((cell, i) => (
                  <td key={i} className="border px-2 py-1 align-top">{cell.replace(/`/g, "")}</td>
                ))}
                <td className="border px-2 py-1 align-top">
                  {r.release}{r.release_date ? `, ${r.release_date}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>Related work and the full design: <code>docs/RELATED_WORK.md</code> and <code>docs/DESIGN.md</code> in the repository.</p>
    </div>
  );
}
