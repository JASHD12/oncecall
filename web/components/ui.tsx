// Shared building blocks of the site (T195). Presentation only: every number they show
// is passed in from site.json by the page.
import Link from "next/link";
import type { ReactNode } from "react";
import { CopyButton } from "@/components/CopyButton";

type Kids = { children: ReactNode; className?: string };

export function Container({ children, className = "" }: Kids) {
  return <div className={`mx-auto w-full max-w-6xl px-4 sm:px-6 ${className}`}>{children}</div>;
}

/** The title block at the top of an inner page. */
export function PageHeader({ eyebrow, title, lead }: { eyebrow?: string; title: string; lead?: ReactNode }) {
  return (
    <header className="space-y-3 pb-5 pt-8 sm:pb-8 sm:pt-14">
      {eyebrow && <p className="text-sm font-semibold uppercase tracking-wider text-link">{eyebrow}</p>}
      <h1 className="text-3xl font-bold tracking-tight text-heading sm:text-4xl">{title}</h1>
      {lead && <div className="max-w-3xl leading-relaxed text-muted sm:text-lg">{lead}</div>}
    </header>
  );
}

export function Section({
  id,
  title,
  lead,
  children,
  className = "",
}: Kids & { id?: string; title?: ReactNode; lead?: ReactNode }) {
  return (
    <section id={id} className={`scroll-mt-32 space-y-4 py-5 sm:py-8 ${className}`}>
      {title && <h2 className="text-2xl font-bold tracking-tight text-heading">{title}</h2>}
      {lead && <div className="max-w-3xl leading-relaxed text-muted">{lead}</div>}
      {children}
    </section>
  );
}

/** A white panel; `flush` drops the padding (for a table that runs to the edges). */
/** A wide table that scrolls sideways; a keyboard user can focus it and scroll with the arrow keys. */
export function ScrollCard({ children, label }: Kids & { label: string }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto rounded-2xl border border-line bg-card shadow-sm">
      {children}
    </div>
  );
}

export function Card({ children, className = "", flush, "data-testid": testid }: Kids & { flush?: boolean; "data-testid"?: string }) {
  return <div data-testid={testid} className={`rounded-2xl border border-line bg-card shadow-sm ${flush ? "" : "p-5"} ${className}`}>{children}</div>;
}

export type Tone = "repeat" | "once" | "held" | "brand" | "neutral";

const BADGE: Record<Tone, string> = {
  repeat: "bg-repeat-soft text-repeat ring-repeat-line",
  once: "bg-once-soft text-once ring-once-line",
  held: "bg-held-soft text-held ring-held-line",
  brand: "bg-accent-soft text-link ring-accent-line",
  neutral: "bg-subtle text-body ring-line",
};

export function Badge({ tone = "neutral", children, className = "" }: Kids & { tone?: Tone }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${BADGE[tone]} ${className}`}>
      {children}
    </span>
  );
}

/** A tone for a verdict word used in the results. */
export function toneOf(verdict: string): Tone {
  if (verdict === "repeats" || verdict === "repeated") return "repeat";
  if (verdict === "safe" || verdict === "once") return "once";
  if (verdict === "silent_replay" || verdict.startsWith("held")) return "held";
  return "neutral";
}

/** A large number with what it means; links to its evidence when `href` is given. */
export function Stat({
  value,
  label,
  detail,
  href,
  tone = "neutral",
}: {
  value: ReactNode;
  label: ReactNode;
  detail?: ReactNode;
  href?: string;
  tone?: Tone;
}) {
  const colour = tone === "repeat" ? "text-repeat" : tone === "once" ? "text-once" : tone === "brand" ? "text-link" : "text-heading";
  const body = (
    <>
      <p className={`text-3xl font-bold tracking-tight sm:text-4xl ${colour}`}>{value}</p>
      <p className="mt-1 font-semibold text-heading">{label}</p>
      {detail && <p className="mt-1 text-sm leading-relaxed text-muted">{detail}</p>}
      {href && <p className="mt-3 text-sm font-semibold text-link">See the evidence →</p>}
    </>
  );
  const cls = "block h-full rounded-2xl border border-line bg-card p-5 shadow-sm";
  return href ? (
    <Link href={href} className={`${cls} transition hover:border-accent-line hover:shadow-md`}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

/** A dark command block with a copy button. */
export function CodeBlock({ code, label, testid, wrap }: { code: string; label?: string; testid?: string; wrap?: boolean }) {
  return (
    <div className="overflow-hidden rounded-xl bg-ink text-slate-100 shadow-sm ring-1 ring-white/10">
      <div className="flex items-center justify-between gap-2 border-b border-white/10 px-3 py-1.5">
        <span className="text-xs text-slate-400">{label ?? "shell"}</span>
        <CopyButton text={code} />
      </div>
      <pre
        data-testid={testid}
        {...(wrap ? {} : { role: "region", "aria-label": `${label ?? "shell"} code`, tabIndex: 0 })}
        className={`px-4 py-3 font-mono text-[13px] leading-relaxed ${wrap ? "whitespace-pre-wrap [overflow-wrap:anywhere]" : "overflow-x-auto"}`}
      >
        {code}
      </pre>
    </div>
  );
}

type ButtonProps = { href: string; children: ReactNode; variant?: "primary" | "secondary" | "dark"; external?: boolean; testid?: string };

const BUTTON = {
  primary: "bg-accent text-on-accent hover:bg-accent-strong shadow-sm",
  secondary: "bg-card text-heading ring-1 ring-inset ring-line-strong hover:bg-subtle",
  dark: "bg-white/10 text-white ring-1 ring-inset ring-white/20 hover:bg-white/15",
};

export function ButtonLink({ href, children, variant = "primary", external, testid }: ButtonProps) {
  const cls = `inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition ${BUTTON[variant]}`;
  return external ? (
    <a href={href} className={cls} data-testid={testid} target="_blank" rel="noreferrer">
      {children}
    </a>
  ) : (
    <Link href={href} className={cls} data-testid={testid}>
      {children}
    </Link>
  );
}

export function GitHubIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={className} fill="currentColor">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
    </svg>
  );
}
