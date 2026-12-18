import type { Metadata } from "next";
import { data } from "@/lib/data";
import { Card, Container, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = {
  title: "Method and limits",
  description: "How each case is run, what oncecall can and cannot promise, the limits of the results, and what neighbouring tools check.",
};

const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

export default function Method() {
  return (
    <Container>
      <PageHeader eyebrow="Method" title="Method and limits" />
      <div className="prose-site max-w-3xl text-slate-700">
        <Section title="How a case is run">
          <p>
            Each case calls one write tool through a fault proxy. The proxy lets the call through and then breaks the
            answer: it loses the response, times out after the service committed, or returns an error after the commit.
            The caller retries once. Afterwards a separate read of the service&apos;s own state counts how many times the
            action really happened. One effect is safe; two is a repeat.
          </p>
        </Section>
        <Section title="What oncecall can and cannot promise">
          <ul className="space-y-2">
            <Point tone="bg-once">If the service accepts an idempotency key, a retry reuses the key and the service does the action once.</Point>
            <Point tone="bg-once">If the service lets you read back whether the action happened, oncecall checks before retrying.</Point>
            <Point tone="bg-held">If the service offers neither, oncecall cannot know. It holds the call and asks, instead of guessing.</Point>
            <Point tone="bg-repeat">A duplicated delivery is only safe with keys; read-back cannot tell two deliveries apart.</Point>
          </ul>
        </Section>
        <Section title="Limits">
          <ul className="list-disc space-y-1 pl-5">
            <li>The audit runs each server against a local back end, not against real accounts.</li>
            <li>The playground uses a scripted agent and a simulated service, not a language model.</li>
            <li>Counts are for the versions named in the results; newer versions may behave differently.</li>
          </ul>
        </Section>
      </div>
      <Section
        id="neighbours"
        title="What each tool checks"
        lead={
          <p>
            Other tools look at the same problem from other sides. Each cell comes from the tool&apos;s own files or a run,
            noted in <code className="code-inline">docs/SOURCES.md</code>.
          </p>
        }
      >
        <Card flush className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm" data-testid="neighbours">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                {data.neighbours.columns.map((c) => (
                  <th key={c} className="px-3 py-2.5 align-top font-semibold">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.neighbours.rows.map((r) => (
                <tr key={r.name} className={r.name === "oncecall" ? "bg-brand-50/60" : undefined}>
                  <td className="px-3 py-2 align-top font-semibold text-ink">
                    {r.link ? (
                      <a className="hover:underline" href={r.link}>
                        {r.name}
                      </a>
                    ) : (
                      r.name
                    )}
                  </td>
                  {[r.tests, r.state, r.faults, r.ci, r.safe, r.licence].map((cell, i) => (
                    <td key={i} className="px-3 py-2 align-top text-slate-600">
                      {cell.replace(/`/g, "")}
                    </td>
                  ))}
                  <td className="px-3 py-2 align-top text-slate-600">
                    {r.release}
                    {r.release_date ? `, ${r.release_date}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <p className="text-sm text-slate-600">
          Related work and the full design:{" "}
          <a className="font-semibold text-brand-600 hover:underline" href={file("docs/RELATED_WORK.md")}>
            docs/RELATED_WORK.md
          </a>{" "}
          and{" "}
          <a className="font-semibold text-brand-600 hover:underline" href={file("docs/DESIGN.md")}>
            docs/DESIGN.md
          </a>
          .
        </p>
      </Section>
    </Container>
  );
}

function Point({ tone, children }: { tone: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span aria-hidden="true" className={`mt-2.5 h-2 w-2 shrink-0 rounded-full ${tone}`} />
      <span>{children}</span>
    </li>
  );
}
