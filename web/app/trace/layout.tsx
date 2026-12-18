import type { Metadata } from "next";

// The page is a client component; its title and description live here (T195).
export const metadata: Metadata = {
  title: "Trace",
  description: "One run of the playground, step by step, with the service's ground truth and oncecall's decision log.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
