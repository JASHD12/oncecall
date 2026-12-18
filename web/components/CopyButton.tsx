"use client";

import { useState } from "react";

/** Copies `text` to the clipboard and says so for two seconds. */
export function CopyButton({ text, className = "" }: { text: string; className?: string }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 2000);
    } catch {
      setDone(false);
    }
  }
  return (
    <button
      type="button"
      onClick={copy}
      aria-label={done ? "Copied" : "Copy to clipboard"}
      className={`shrink-0 rounded-md border border-white/15 px-2 py-1 text-xs font-medium text-slate-300 hover:bg-white/10 ${className}`}
    >
      {done ? "Copied" : "Copy"}
    </button>
  );
}
