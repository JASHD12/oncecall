"use client";

import { useState, type KeyboardEvent, type ReactNode } from "react";

/** Tabs with the keyboard pattern of the ARIA guide: arrows, Home and End move and select. */
export function Tabs({ name, tabs }: { name: string; tabs: { id: string; title: string; body: ReactNode }[] }) {
  const [active, setActive] = useState(0);
  function navigate(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const next = {
      ArrowRight: (index + 1) % tabs.length, ArrowLeft: (index + tabs.length - 1) % tabs.length,
      Home: 0, End: tabs.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setActive(next);
    document.getElementById(`tab-${tabs[next].id}`)?.focus();
  }
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-card shadow-sm">
      <div role="tablist" aria-label={name} className="flex border-b border-line bg-subtle p-1.5">
        {tabs.map((tab, index) => (
          <button type="button" role="tab" key={tab.id} id={`tab-${tab.id}`}
            aria-selected={index === active} aria-controls={`panel-${tab.id}`} tabIndex={active === index ? 0 : -1}
            onClick={() => setActive(index)} onKeyDown={(e) => navigate(e, index)}
            className="min-h-11 min-w-0 flex-1 rounded-lg px-1 text-xs font-semibold text-body hover:bg-accent-soft aria-selected:hover:bg-accent-strong aria-selected:bg-accent aria-selected:text-on-accent sm:text-sm">
            {tab.title}
          </button>
        ))}
      </div>
      {tabs.map((tab, index) => (
        <div role="tabpanel" key={tab.id} id={`panel-${tab.id}`} aria-labelledby={`tab-${tab.id}`}
          hidden={active !== index} tabIndex={0} className="focus-visible:-outline-offset-2">{tab.body}</div>
      ))}
    </div>
  );
}
