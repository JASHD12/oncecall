import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";
import { NOTICE } from "@/lib/notice";
import { data } from "@/lib/data";
import { Container, GitHubIcon } from "@/components/ui";
import { MobileMenu } from "@/components/MobileMenu";
import { NavLinks, type NavItem } from "@/components/NavLinks";
import { ThemeToggle, THEME_SCRIPT } from "@/components/ThemeToggle";

const repo = data.project.repository;
const DESCRIPTION =
  "When an AI agent's tool call fails and is retried, does the payment go out twice? oncecall tests MCP servers and agent frameworks for repeated side effects, and keeps retried calls to one effect.";

// Link previews need absolute addresses: the canonical one is the Pages site of the
// repository (site.json, `project.site`), wherever this copy is served from.
export const metadata: Metadata = {
  metadataBase: data.project.site ? new URL(`${data.project.site}/`) : undefined,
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

const NAV: NavItem[] = [
  { href: "/try/", label: "Try it", also: ["/decide/", "/tour/", "/playground/", "/trace/", "/explore/"] },
  { href: "/results/", label: "Results" },
  { href: "/guide/", label: "Guide" },
  { href: "/review/", label: "Engineering", also: ["/method/"] },
];

const FOOTER = [
  {
    title: "Try it",
    links: [
      { href: "/try/", label: "Everything to try" },
      { href: "/decide/", label: "You are the agent" },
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
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="flex min-h-screen flex-col bg-page text-body">
        <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-ink focus:p-3 focus:text-white">Skip to content</a>
        <aside aria-label="Notice" data-testid="notice" className="bg-ink px-4 py-1.5 text-center text-xs text-slate-300">
          {NOTICE}
        </aside>
        <header className="sticky top-0 z-40 border-b border-line bg-card/85 backdrop-blur">
          <Container className="flex h-14 items-center justify-between gap-4">
            <Link href="/" className="flex items-center gap-2 font-bold tracking-tight text-heading">
              <Logo />
              oncecall
            </Link>
            <nav aria-label="Main" className="ml-auto hidden items-center gap-1 md:flex">
              <NavLinks nav={NAV} className="rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-subtle hover:text-heading" />
              <a
                href={repo}
                className="ml-2 inline-flex items-center gap-2 rounded-lg bg-heading px-3 py-1.5 text-sm font-semibold text-page hover:opacity-90"
              >
                <GitHubIcon /> GitHub
              </a>
            </nav>
            <div className="flex items-center gap-1">
              <ThemeToggle />
              <MobileMenu nav={NAV} repo={repo} />
            </div>
          </Container>
        </header>
        <main id="content" tabIndex={-1} className="flex-1 scroll-mt-16 focus:outline-none">{children}</main>
        <footer className="mt-8 border-t sm:mt-16 border-line bg-subtle">
          <Container className="grid grid-cols-2 gap-8 py-8 sm:py-10 lg:grid-cols-4">
            <div className="col-span-2 space-y-2">
              <p className="flex items-center gap-2 font-bold text-heading">
                <Logo /> oncecall
              </p>
              <p className="hidden max-w-sm text-sm leading-relaxed text-muted sm:block">
                Tests whether an interrupted AI-agent tool call is safe to retry, and keeps retried calls to one
                effect where the service makes that possible. Open source, MIT.
              </p>
              <a href={repo} className="inline-flex items-center gap-2 text-sm font-semibold text-heading hover:text-link">
                <GitHubIcon /> Source code on GitHub
              </a>
              {data.project.dataset && (
                <a href={data.project.dataset} className="block text-sm font-semibold text-heading hover:text-link">
                  Results dataset on Hugging Face
                </a>
              )}
            </div>
            {FOOTER.map((col) => (
              <div key={col.title}>
                <p className="text-sm font-semibold text-heading">{col.title}</p>
                <ul className="mt-2 space-y-1.5">
                  {col.links.map((l) => (
                    <li key={l.href}>
                      <Link href={l.href} className="text-sm text-muted hover:text-link">
                        {l.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </Container>
          <Container className="flex flex-wrap justify-between gap-x-6 gap-y-1 border-t border-line py-4 text-xs text-muted">
            <p>{data.licence}</p>
            <p>
              Built by{" "}
              <a data-testid="builder" href={data.project.builder.url} className="font-semibold text-heading underline underline-offset-2 hover:text-link">
                {data.project.builder.name}
              </a>
            </p>
          </Container>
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
