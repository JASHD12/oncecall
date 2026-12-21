"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export type NavItem = { href: string; label: string; also?: string[] };

/** Links of the main menu. The current page is marked, and so is the entry it belongs to. */
export function NavLinks({ nav, className }: { nav: NavItem[]; className: string }) {
  const path = usePathname().replace(/\/?$/, "/");
  return nav.map((n) => (
    <Link
      key={n.href}
      href={n.href}
      aria-current={path === n.href ? "page" : n.also?.includes(path) ? "true" : undefined}
      className={`${className} aria-[current]:bg-accent-soft aria-[current]:text-link`}
    >
      {n.label}
    </Link>
  ));
}
