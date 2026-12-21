import type { Metadata } from "next";
import { DecideGame, type Round } from "@/components/DecideRound";
import { Container, PageHeader } from "@/components/ui";
import decide from "@/data/decide.json";
import { data } from "@/lib/data";

export const metadata: Metadata = {
  title: "You are the agent",
  description: "Your tool call timed out. Call again, look it up, ask, or report done? Six short rounds against a simulated service.",
};

export default function Decide() {
  const { checked, ambiguous } = data.cases;
  return (
    <Container>
      <PageHeader
        eyebrow="You are the agent"
        title="The request timed out. What now?"
        lead="Six rounds, at most three moves each. The answer to your call was lost, or the call was. You cannot see which."
      />
      <DecideGame
        rounds={decide.rounds as unknown as Round[]}
        model={`A real model, in the recorded study: where the service ignored keys, Claude Haiku 5.5 read the record after an error and did not send the call again in ${checked} of ${ambiguous} episodes.`}
      />
      <p className="py-6 text-xs leading-5 text-muted">
        Every path was played by oncecall against its simulated services and stored with the site. Your moves stay in this tab.
      </p>
    </Container>
  );
}
