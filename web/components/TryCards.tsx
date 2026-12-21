"use client";

import Link from "next/link";
import { useApi } from "@/lib/api";
import { Badge, Card } from "@/components/ui";

type Thing = { href: string; title: string; time: string; text: string; live?: true };

// Only finished features get a card (T210).
const THINGS: Thing[] = [
  {
    href: "/decide/",
    title: "You are the agent",
    time: "3 minutes",
    text: "Your call timed out. Call again, look it up, ask, or report done? Then see what really happened.",
  },
  {
    href: "/tour/",
    title: "Watch the demo",
    time: "1 minute",
    text: "One failure, three outcomes: paid twice, paid once, and held for a person.",
  },
  {
    href: "/playground/",
    title: "Playground",
    time: "3 minutes",
    text: "Pick the task, the failure and the protection. See what the agent was told and what the service recorded.",
  },
  {
    href: "/trace/",
    title: "Trace inspector",
    time: "3 minutes",
    text: "Step through one payment and see each decision of the proxy, with its reason.",
  },
  {
    href: "/explore/",
    title: "Explore the data",
    time: "5 minutes",
    text: "Filter every recorded run of a real model by framework, failure and protection.",
  },
  {
    href: "/playground/#practice",
    title: "Practice server",
    time: "10 minutes",
    text: "A simulated bank as your own MCP server. Point the checker or your own agent at it.",
    live: true,
  },
];

const STATUS = {
  checking: { tone: "neutral", text: "Needs the live server · checking" },
  live: { tone: "once", text: "Needs the live server · ready" },
  waking: { tone: "held", text: "Needs the live server · waking up" },
} as const;

/** One card per thing to try, and whether it works while the live server sleeps. */
export function TryCards() {
  const status = STATUS[useApi()];
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="try-cards">
      {THINGS.map((t) => (
        <li key={t.href}>
          <Card className="relative flex h-full flex-col gap-3 transition focus-within:border-accent-line hover:border-accent-line hover:shadow-md">
            <div className="flex items-baseline justify-between gap-3">
              <h2 className="text-lg font-bold tracking-tight text-heading">
                <Link href={t.href} className="after:absolute after:inset-0">{t.title}</Link>
              </h2>
              <span className="shrink-0 text-sm text-muted">{t.time}</span>
            </div>
            <p className="flex-1 text-sm leading-relaxed text-muted">{t.text}</p>
            <p>
              {t.live ? <Badge tone={status.tone}>{status.text}</Badge> : <Badge>Works offline</Badge>}
            </p>
          </Card>
        </li>
      ))}
    </ul>
  );
}
