import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import { NOTICE } from "@/lib/notice";

export const metadata: Metadata = {
  title: "oncecall",
  description: "Does a retried AI-agent tool call repeat its side effect?",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="mx-auto max-w-4xl px-4 py-6 text-slate-900">
        <header className="mb-6 flex flex-wrap items-baseline gap-4 border-b pb-3">
          <Link href="/" className="text-xl font-semibold">oncecall</Link>
          <nav className="flex gap-4 text-sm">
            <Link href="/tour/">Demo</Link>
            <Link href="/results/">Results</Link>
            <Link href="/explore/">Explore</Link>
            <Link href="/playground/">Playground</Link>
            <Link href="/guide/">Guide</Link>
            <Link href="/review/">For reviewers</Link>
            <Link href="/method/">Method and limits</Link>
          </nav>
        </header>
        <p role="note" data-testid="notice" className="mb-6 rounded bg-amber-50 p-3 text-sm">
          {NOTICE}
        </p>
        <main>{children}</main>
      </body>
    </html>
  );
}
