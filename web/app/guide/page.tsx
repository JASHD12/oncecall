import { data } from "@/lib/data";

// The field guide "Make a write tool safe to retry" (T175). The patterns and the result
// `oncecall check` gives for each example server come from site.json; CI runs them.
const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

export default function Guide() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Make a write tool safe to retry</h1>
      <p>
        A client that loses the answer to a tool call cannot tell whether the action happened. If it sends
        the call again, the tool runs again unless it was built for that. Each pattern has a failing and a
        fixed MCP server of at most 40 lines; <code>oncecall check</code> gives each the result below, in CI.
      </p>
      <aside data-testid="spec-box" className="rounded border p-3 text-sm">
        <p className="font-semibold">What the MCP specification says (version 2026-07-28)</p>
        <p>
          A broken response stream loses the in-flight request, and the client must re-issue it as a new
          request. The specification defines no idempotency key, so whether that repeats the effect is up
          to the tool. Tool annotations such as <code>idempotentHint</code> are hints, untrusted unless they
          come from a trusted server.
        </p>
      </aside>
      <table data-testid="patterns" className="w-full text-sm">
        <thead>
          <tr className="text-left">
            <th>pattern</th>
            <th>failing server</th>
            <th>fixed server</th>
          </tr>
        </thead>
        <tbody>
          {data.guide.map((g) => (
            <tr key={g.pattern} className="border-t">
              <td>{g.title}</td>
              <td>
                <a className="underline" href={file(`examples/guide/${g.pattern}/failing.py`)}>{g.failing}</a>
                {g.strict && " (--strict)"}
              </td>
              <td>
                <a className="underline" href={file(`examples/guide/${g.pattern}/fixed.py`)}>{g.fixed}</a>
                {g.strict && " (--strict)"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-sm">
        The facts, limits and sources of each pattern:{" "}
        <a className="underline" href={file("docs/guide/README.md")}>docs/guide/README.md</a>. Run them all with{" "}
        <code>make guide-examples</code>.
      </p>
    </div>
  );
}
