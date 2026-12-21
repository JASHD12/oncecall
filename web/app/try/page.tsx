import type { Metadata } from "next";
import { TryCards } from "@/components/TryCards";
import { CodeBlock, Container, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = {
  title: "Try it",
  description: "Everything you can try in oncecall: six rounds as the agent, a demo, a playground, a practice server and the recorded data.",
};

export default function Try() {
  return (
    <Container>
      <PageHeader
        eyebrow="Try it"
        title="What would you like to try?"
        lead="No account and nothing to install. Every service is simulated, so nothing you do here moves money or sends a message."
      />
      <TryCards />
      <Section id="terminal" title="On your own computer" lead="The same story in a terminal: a retried payment made twice, then once.">
        <div className="max-w-xl">
          <CodeBlock wrap code="uvx oncecall-mcp demo" label="Needs uv" />
        </div>
      </Section>
    </Container>
  );
}
