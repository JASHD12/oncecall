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
        lead="A timeout can hide a completed action. Compare each failing MCP server with its fix, then reproduce the checks locally. CI runs both versions of each example."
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
      <Section title="Compare the implementations" lead="Select a result to open the corresponding server code. The strict check also flags repeats when the tool makes no claim about retry safety.">
        <Card flush className="overflow-x-auto">
          <table data-testid="patterns" className="w-full table-fixed text-sm sm:table-auto">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="w-[45%] px-1.5 py-3 sm:px-4">pattern</th>
                <th className="px-1.5 py-3 sm:px-4">failing server</th>
                <th className="px-1.5 py-3 sm:px-4">fixed server</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.guide.map((g) => (
                <tr key={g.pattern}>
                  <th scope="row" className="px-1.5 py-3 text-left font-medium text-ink sm:px-4 [overflow-wrap:anywhere]">{g.title}</th>
                  <td className="px-1.5 py-3 sm:px-4">
                    <a className="inline-flex min-h-9 items-center hover:underline" aria-label={`Open failing server for ${g.title}, result ${g.failing}`} href={file(`examples/guide/${g.pattern}/failing.py`)}>
                      <Badge tone="repeat">{g.failing}</Badge>
                    </a>
                    {g.strict && <span className="block text-xs text-slate-600 sm:ml-1 sm:inline">(--strict)</span>}
                  </td>
                  <td className="px-1.5 py-3 sm:px-4">
                    <a className="inline-flex min-h-9 items-center hover:underline" aria-label={`Open fixed server for ${g.title}, result ${g.fixed}`} href={file(`examples/guide/${g.pattern}/fixed.py`)}>
                      <Badge tone="once">{g.fixed}</Badge>
                    </a>
                    {g.strict && <span className="block text-xs text-slate-600 sm:ml-1 sm:inline">(--strict)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <p className="text-sm text-slate-600">
          Read the{" "}
          <a className="font-semibold text-brand-600 hover:underline" href={file("docs/guide/README.md")}>
            field guide and its limits
          </a>
          . Run all the examples from a local checkout.
        </p>
        <div className="max-w-md">
          <CodeBlock code="make guide-examples" />
        </div>
      </Section>
    </Container>
  );
}
