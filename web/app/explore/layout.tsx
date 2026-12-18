import type { Metadata } from "next";

// The page is a client component; its title and description live here (T195).
export const metadata: Metadata = {
  title: "Explore the replication",
  description: "Filter every episode of the real-model replication on IdempotencyBench by framework, failure, protection and task.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
