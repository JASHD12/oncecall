import type { Metadata } from "next";
import { data } from "@/lib/data";
import { Badge, Card, CodeBlock, Container, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = {
  title: "Make a write tool safe to retry",
  description: "A field guide for MCP server authors: patterns that make a write tool safe to retry, each with a failing and a fixed server checked in CI.",
};

// The field guide "Make a write tool safe to retry" (T175). The patterns and the result
// `oncecall check` gives for each example server come from site.json; CI runs them.
const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

export default function Guide() {
  return (
    <Container>
      <PageHeader
        eyebrow="Field guide"
        title="Make a write tool safe to retry"
        lead="A client that loses the answer to a tool call cannot tell whether the action happened. If it sends the call again, the tool runs again unless it was built for that. Each pattern below has a failing and a fixed MCP server of at most 40 lines; oncecall check gives each the result shown, in CI."
      />
      <aside data-testid="spec-box" className="rounded-2xl border border-brand-200 bg-brand-50 p-5 text-sm leading-relaxed text-slate-700">
        <p className="font-semibold text-brand-700">What the MCP specification says (version 2026-07-28)</p>
        <p className="mt-1">
          A broken response stream loses the in-flight request, and the client must re-issue it as a new request. The
          specification defines no idempotency key, so whether that repeats the effect is up to the tool. Tool annotations
          such as <code className="code-inline">idempotentHint</code> are hints, untrusted unless they come from a trusted
          server.
        </p>
      </aside>
      <Section title="The patterns">
        <Card flush className="overflow-x-auto">
          <table data-testid="patterns" className="w-full min-w-[560px] text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2.5">pattern</th>
                <th className="px-4 py-2.5">failing server</th>
                <th className="px-4 py-2.5">fixed server</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.guide.map((g) => (
                <tr key={g.pattern}>
                  <td className="px-4 py-2.5 font-medium text-ink">{g.title}</td>
                  <td className="px-4 py-2.5">
                    <a className="hover:underline" href={file(`examples/guide/${g.pattern}/failing.py`)}>
                      <Badge tone="repeat">{g.failing}</Badge>
                    </a>
                    {g.strict && <span className="ml-1 text-xs text-slate-500">(--strict)</span>}
                  </td>
                  <td className="px-4 py-2.5">
                    <a className="hover:underline" href={file(`examples/guide/${g.pattern}/fixed.py`)}>
                      <Badge tone="once">{g.fixed}</Badge>
                    </a>
                    {g.strict && <span className="ml-1 text-xs text-slate-500">(--strict)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <p className="text-sm text-slate-600">
          The facts, limits and sources of each pattern:{" "}
          <a className="font-semibold text-brand-600 hover:underline" href={file("docs/guide/README.md")}>
            docs/guide/README.md
          </a>
          . Run them all from a checkout:
        </p>
        <div className="max-w-md">
          <CodeBlock code="make guide-examples" />
        </div>
      </Section>
    </Container>
  );
}
