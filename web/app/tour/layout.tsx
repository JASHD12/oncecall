import type { Metadata } from "next";

// The page is a client component; its title and description live here (T195).
export const metadata: Metadata = {
  title: "The 60-second demo",
  description: "Watch a retried payment go out twice, then once with oncecall, then held when the service offers no way to check.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
