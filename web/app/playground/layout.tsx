import type { Metadata } from "next";

// The page is a client component; its title and description live here (T195).
export const metadata: Metadata = {
  title: "Playground",
  description: "Pick a failure and a protection, and see whether a retried tool call repeats its effect; get your own practice MCP server.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
