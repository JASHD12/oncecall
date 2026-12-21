"use client";

import { useEffect, useState } from "react";

const THEMES = ["system", "light", "dark"] as const;
type Theme = (typeof THEMES)[number];
const KEY = "oncecall-theme";

/** Runs in <head> before the first paint, so a chosen theme never flashes. The choice
 *  stays in this browser; it is not sent anywhere. */
export const THEME_SCRIPT = `try{var t=localStorage.getItem("${KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

const ICON: Record<Theme, React.ReactNode> = {
  system: <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></>,
  light: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  dark: <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5Z" />,
};

/** One button that steps through system, light and dark. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("system");
  useEffect(() => {
    const chosen = document.documentElement.dataset.theme;
    if (chosen === "light" || chosen === "dark") setTheme(chosen);
  }, []);
  function next() {
    const to = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
    setTheme(to);
    if (to === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = to;
    try {
      if (to === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, to);
    } catch {
      // Storage is switched off: the choice holds for this page only.
    }
  }
  return (
    <button type="button" onClick={next} data-testid="theme" title={`Theme: ${theme}`}
      className="inline-flex size-9 shrink-0 items-center justify-center rounded-md text-muted hover:bg-subtle hover:text-heading">
      <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {ICON[theme]}
      </svg>
      <span className="sr-only" aria-live="polite">Theme: {theme}</span>
    </button>
  );
}
