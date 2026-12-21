import Link from "next/link";
import type { Metadata } from "next";
import { data } from "@/lib/data";
import { ScrollCard, Container, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = {
  title: "Method and limits",
  description: "How each case is run, what oncecall can and cannot promise, the limits of the results, and what neighbouring tools check.",
};

const repo = data.project.repository;
const file = (path: string) => `${repo}/blob/main/${path}`;

export default function Method() {
  return (
    <Container>
      <PageHeader eyebrow="Method" title="Method and limits"
        lead="A success message only tells us that a reply arrived. To detect a duplicate, we check the service’s own record after the retry." />
      <ol aria-label="How a case is run" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Send a request", "Call a write tool through a proxy that can interrupt the reply."],
          ["Interrupt the reply", "After the service commits, drop the reply or return a timeout or an error."],
          ["Retry once", "Send the request again with the same inputs."],
          ["Count the effects", "Read the service record independently. Two payments for one invoice reveal a duplicate."],
        ].map(([title, detail], i) => (
          <li key={title} className="rounded-xl bg-accent-soft p-4">
            <h2 className="font-bold text-heading"><span className="mr-2 text-link">{i + 1}</span>{title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-body">{detail}</p>
          </li>
        ))}
      </ol>
      <nav aria-label="Check the method" className="mt-5 flex flex-wrap gap-x-6 gap-y-3 text-sm font-semibold text-link">
        <Link href="/trace/" className="hover:underline">Inspect a duplicate payment →</Link>
        <a href="#neighbours" className="hover:underline">Compare testing tools ↓</a>
      </nav>
      <div className="prose-site max-w-3xl text-body">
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
            <li>The default playground uses a scripted agent. A live model is optional when enabled. The service is always simulated.</li>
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
        <ScrollCard label="What each tool checks">
          <table className="w-full min-w-[900px] text-sm" data-testid="neighbours">
            <thead className="bg-subtle text-left text-xs text-muted">
              <tr>
                {data.neighbours.columns.map((c) => (
                  <th key={c} className="px-3 py-2.5 align-top font-semibold">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.neighbours.rows.map((r) => (
                <tr key={r.name} className={r.name === "oncecall" ? "bg-accent-soft/60" : undefined}>
                  <td className="sticky left-0 max-w-36 bg-card px-3 py-2 align-top font-semibold text-heading [overflow-wrap:anywhere]">
                    {r.link ? (
                      <a className="hover:underline" href={r.link}>
                        {r.name}
                      </a>
                    ) : (
                      r.name
                    )}
                  </td>
                  {[r.tests, r.state, r.faults, r.ci, r.safe, r.licence].map((cell, i) => (
                    <td key={i} className="px-3 py-2 align-top text-muted">
                      {cell.replace(/`/g, "")}
                    </td>
                  ))}
                  <td className="px-3 py-2 align-top text-muted">
                    {r.release}
                    {r.release_date ? `, ${r.release_date}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollCard>
        <p className="text-sm text-muted">
          Related work and the full design:{" "}
          <a className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={file("docs/RELATED_WORK.md")}>
            docs/RELATED_WORK.md
          </a>{" "}
          and{" "}
          <a className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current" href={file("docs/DESIGN.md")}>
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
