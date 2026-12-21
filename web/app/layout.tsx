import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";
import { NOTICE } from "@/lib/notice";
import { data } from "@/lib/data";
import { Container, GitHubIcon } from "@/components/ui";
import { MobileMenu } from "@/components/MobileMenu";

const repo = data.project.repository;
const DESCRIPTION =
  "When an AI agent's tool call fails and is retried, does the payment go out twice? oncecall tests MCP servers and agent frameworks for repeated side effects, and keeps retried calls to one effect.";

// The root export has its own preview image. Keep the GitHub Pages subpath for
// builds that use the published repository address.
const site = process.env.NEXT_PUBLIC_SITE_URL || data.project.site;
export const metadata: Metadata = {
  metadataBase: site ? new URL(`${site.replace(/\/+$/, "")}/`) : undefined,
  title: { default: "oncecall: did your AI agent just do that twice?", template: "%s · oncecall" },
  description: DESCRIPTION,
  openGraph: {
    type: "website",
    siteName: "oncecall",
    title: "oncecall: did your AI agent just do that twice?",
    description: DESCRIPTION,
    images: [{ url: "og.png", width: 1200, height: 630, alt: "oncecall: a retried payment made twice, then once" }],
  },
  twitter: { card: "summary_large_image", images: ["og.png"] },
};

export const viewport: Viewport = { themeColor: "#0b1020" };

const NAV = [
  { href: "/tour/", label: "Demo" },
  { href: "/results/", label: "Results" },
  { href: "/playground/", label: "Playground" },
  { href: "/guide/", label: "Guide" },
  { href: "/review/", label: "Engineering" },
];

const FOOTER = [
  {
    title: "Try it",
    links: [
      { href: "/tour/", label: "60-second demo" },
      { href: "/playground/", label: "Playground" },
      { href: "/trace/", label: "Trace inspector" },
      { href: "/explore/", label: "Explore the data" },
    ],
  },
  {
    title: "Learn",
    links: [
      { href: "/results/", label: "Results" },
      { href: "/guide/", label: "Make a tool safe to retry" },
      { href: "/method/", label: "Method & limits" },
      { href: "/review/", label: "Engineering tour" },
    ],
  },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col bg-white text-slate-800">
        <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-ink focus:p-3 focus:text-white">Skip to content</a>
        <p role="note" data-testid="notice" className="bg-ink px-4 py-1.5 text-center text-xs text-slate-300">
          {NOTICE}
        </p>
        <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/85 backdrop-blur">
          <Container className="flex h-14 items-center justify-between gap-4">
            <Link href="/" className="flex items-center gap-2 font-bold tracking-tight text-ink">
              <Logo />
              oncecall
            </Link>
            <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
              {NAV.map((n) => (
                <Link key={n.href} href={n.href} className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-ink">
                  {n.label}
                </Link>
              ))}
              <a
                href={repo}
                className="ml-2 inline-flex items-center gap-2 rounded-lg bg-ink px-3 py-1.5 text-sm font-semibold text-white hover:bg-slate-800"
              >
                <GitHubIcon /> GitHub
              </a>
            </nav>
            <MobileMenu nav={NAV} repo={repo} />
          </Container>
        </header>
        <main id="content" tabIndex={-1} className="flex-1 scroll-mt-16 focus:outline-none">{children}</main>
        <footer className="mt-16 border-t border-slate-200 bg-slate-50">
          <Container className="grid gap-8 py-10 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-2 lg:col-span-2">
              <p className="flex items-center gap-2 font-bold text-ink">
                <Logo /> oncecall
              </p>
              <p className="max-w-sm text-sm leading-relaxed text-slate-600">
                Tests whether an interrupted AI-agent tool call is safe to retry, and keeps retried calls to one
                effect where the service makes that possible. Open source, MIT.
              </p>
              <a href={repo} className="inline-flex items-center gap-2 text-sm font-semibold text-ink hover:text-brand-600">
                <GitHubIcon /> Source code on GitHub
              </a>
              {data.project.dataset && (
                <a href={data.project.dataset} className="block text-sm font-semibold text-ink hover:text-brand-600">
                  Results dataset on Hugging Face
                </a>
              )}
            </div>
            {FOOTER.map((col) => (
              <div key={col.title}>
                <p className="text-sm font-semibold text-ink">{col.title}</p>
                <ul className="mt-2 space-y-1.5">
                  {col.links.map((l) => (
                    <li key={l.href}>
                      <Link href={l.href} className="text-sm text-slate-600 hover:text-brand-600">
                        {l.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </Container>
          <Container className="border-t border-slate-200 py-4 text-xs text-slate-500">{data.licence}</Container>
        </footer>
      </body>
    </html>
  );
}

/** Two arrows that become one: a retried call with one effect. */
function Logo() {
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="#4f46e5" />
      <path d="M6 8h7m0 0-2.5-2.5M13 8l-2.5 2.5M6 16h7m0 0-2.5-2.5M13 16l-2.5 2.5" stroke="#c7d2fe" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M13 8c3 0 3 4 5 4M13 16c3 0 3-4 5-4" stroke="#fff" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <circle cx="18.5" cy="12" r="1.6" fill="#fff" />
    </svg>
  );
}
