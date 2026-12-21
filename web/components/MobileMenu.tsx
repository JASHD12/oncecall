"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { NavLinks, type NavItem } from "@/components/NavLinks";
import { GitHubIcon } from "@/components/ui";

/** The header's menu on small screens: a <details> that closes when the page changes. */
export function MobileMenu({ nav, repo }: { nav: NavItem[]; repo: string }) {
  const ref = useRef<HTMLDetailsElement>(null);
  const path = usePathname();
  useEffect(() => {
    if (ref.current) ref.current.open = false;
  }, [path]);
  return (
    <details ref={ref} className="relative md:hidden">
      <summary className="cursor-pointer rounded-md px-3 py-1.5 text-sm font-semibold text-heading ring-1 ring-inset ring-line-strong">
        Menu
      </summary>
      <nav aria-label="Mobile" className="absolute right-0 mt-2 flex w-56 flex-col rounded-xl border border-line bg-card p-2 shadow-lg">
        <NavLinks nav={nav} className="rounded-md px-3 py-2 text-sm font-medium text-body hover:bg-subtle" />
        <a href={repo} className="mt-1 flex items-center gap-2 rounded-md px-3 py-2 text-sm font-semibold text-heading hover:bg-subtle">
          <GitHubIcon /> GitHub
        </a>
      </nav>
    </details>
  );
}
