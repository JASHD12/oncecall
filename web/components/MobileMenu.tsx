"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { GitHubIcon } from "@/components/ui";

/** The header's menu on small screens: a <details> that closes when the page changes. */
export function MobileMenu({ nav, repo }: { nav: { href: string; label: string }[]; repo: string }) {
  const ref = useRef<HTMLDetailsElement>(null);
  const path = usePathname();
  useEffect(() => {
    if (ref.current) ref.current.open = false;
  }, [path]);
  return (
    <details ref={ref} className="relative md:hidden">
      <summary className="cursor-pointer rounded-md px-3 py-1.5 text-sm font-semibold text-ink ring-1 ring-inset ring-slate-300">
        Menu
      </summary>
      <nav aria-label="Mobile" className="absolute right-0 mt-2 flex w-56 flex-col rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
        {nav.map((n) => (
          <Link key={n.href} href={n.href} className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
            {n.label}
          </Link>
        ))}
        <a href={repo} className="mt-1 flex items-center gap-2 rounded-md px-3 py-2 text-sm font-semibold text-ink hover:bg-slate-100">
          <GitHubIcon /> GitHub
        </a>
      </nav>
    </details>
  );
}
