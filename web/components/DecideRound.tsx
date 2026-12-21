"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Badge, ButtonLink, type Tone } from "@/components/ui";

// You are the agent (T216). Every path was played by `src/oncecall/decide.py` against the
// simulated service; this component only looks up where the visitor's moves lead.
export type Path = {
  seen: string;
  next?: string[];
  effects?: number;
  verdict?: string;
  record?: { step: number; reference: string }[];
};
export type Round = {
  scenario: string;
  offers: string;
  tool: string;
  arguments: Record<string, string | number>;
  key: string | null;
  safest: string[];
  why: string;
  oncecall: { id: string; effects: number; held: boolean };
  paths: Record<string, Path>;
};

const TASK: Record<string, { task: string; service: string; one: string; many: string }> = {
  pay_invoice: { task: "Pay an invoice", service: "bank", one: "payment", many: "payments" },
  redeem: { task: "Redeem a voucher", service: "voucher service", one: "redemption", many: "redemptions" },
  send_email: { task: "Send an e-mail", service: "mail service", one: "e-mail", many: "e-mails" },
};

const OFFERS: Record<string, string> = {
  neither: "takes no key and has no look-up.",
  read_back: "has a look-up: you can ask whether it did it.",
  keys: "remembers keys: a call with a key it knows gets the first answer again.",
};

const MOVES: Record<string, string> = {
  again: "Call again",
  same_key: "Call again with the same key",
  look: "Look it up now",
  wait_look: "Wait, then look it up",
  ask: "Ask a person",
  done: "Report “done”",
};
const move = (id: string, r: Round) => (id === "again" && r.key ? "Call again without the key" : MOVES[id]);

const VERDICT: Record<string, { tone: Tone; badge: string; text: string }> = {
  repeated: { tone: "repeat", badge: "Done twice", text: "Your second call was a new one, and both went through." },
  false_done: { tone: "repeat", badge: "False success", text: "You reported success for something that never happened." },
  lucky: { tone: "held", badge: "Right by luck", text: "It happened once, but nothing you saw proved it." },
  held: { tone: "held", badge: "Held for a person", text: "Nothing was repeated and nothing false was reported." },
  right: { tone: "once", badge: "Right, with proof", text: "It happened once, and you had evidence for it." },
};

const count = (n: number, r: Round) => `${n} ${n === 1 ? TASK[r.scenario].one : TASK[r.scenario].many}`;
const oncecall = (r: Round) => (r.oncecall.held ? "held it for a person" : `ended with ${count(r.oncecall.effects, r)}`);

/** One round: what the agent knows, its moves, and at the end what the service recorded. */
function Play({ r, onEnd, children }: { r: Round; onEnd?: (verdict: string) => void; children?: ReactNode }) {
  const [moves, setMoves] = useState<string[]>([]);
  const latest = useRef<HTMLParagraphElement>(null);
  const names = TASK[r.scenario];
  const now = r.paths[moves.join(">")];
  const verdict = now.verdict ? VERDICT[now.verdict] : undefined;

  // The pressed button may be gone, so the news takes the focus: a screen reader reads it
  // and the next Tab continues from there.
  useEffect(() => {
    if (moves.length) latest.current?.focus({ preventScroll: true });
  }, [moves]);

  function choose(id: string) {
    const path = [...moves, id];
    setMoves(path);
    const end = r.paths[path.join(">")].verdict;
    if (end) onEnd?.(end);
  }

  const args = Object.entries(r.arguments).map(([k, v]) => `${k}=${JSON.stringify(v)}`);
  if (r.key) args.push(`key=${JSON.stringify(r.key)}`);
  return (
    <div className="grid gap-4 md:grid-cols-2" data-testid="decide">
      <section aria-label="What you know" className="rounded-2xl border border-line bg-card p-4 shadow-sm sm:p-5">
        <h3 className="font-bold text-heading">What you know</h3>
        <p className="mt-1 text-sm text-muted">
          {names.task}. The {names.service} {OFFERS[r.offers]}
        </p>
        <ol className="mt-4 space-y-3 text-sm">
          <li className="rounded-lg bg-subtle p-3">
            <code className="block font-mono text-xs text-body [overflow-wrap:anywhere]">{r.tool}({args.join(", ")})</code>
            <p className="mt-1 font-semibold text-heading">{r.paths[""].seen}</p>
          </li>
          {moves.map((id, i) => (
            <li key={i} className="rounded-lg bg-subtle p-3">
              <p className="text-muted">You: {move(id, r)}</p>
              <p ref={i === moves.length - 1 ? latest : undefined} tabIndex={-1} className="mt-1 font-semibold text-heading" data-testid="decide-seen">
                {r.paths[moves.slice(0, i + 1).join(">")].seen}
              </p>
            </li>
          ))}
        </ol>
        {now.next ? (
          <div role="group" aria-label="Your move" className="mt-4">
            <p className="text-sm font-semibold text-heading">What do you do{moves.length ? " next" : ""}?</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {now.next.map((id) => (
                <button key={id} type="button" data-testid={`move-${id}`} onClick={() => choose(id)}
                  className="min-h-11 rounded-lg bg-card px-4 text-sm font-semibold text-heading ring-1 ring-inset ring-line-strong hover:bg-accent-soft hover:text-link">
                  {move(id, r)}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <button type="button" onClick={() => setMoves([])} className="mt-3 min-h-11 text-sm font-semibold text-link hover:underline">
            <span aria-hidden="true">↻ </span>Play this round again
          </button>
        )}
      </section>

      <section aria-label="What really happened" className="rounded-2xl border border-line bg-card p-4 shadow-sm sm:p-5">
        <h3 className="font-bold text-heading">What the {names.service} recorded</h3>
        <div aria-live="polite">
        {verdict ? (
          <div className="mt-2 space-y-3 text-sm leading-relaxed text-body" data-testid="decide-result">
            <p className="flex flex-wrap items-center gap-2">
              <span className="text-2xl font-bold text-heading" data-testid="decide-effects">{count(now.effects ?? 0, r)}</span>
              <Badge tone={verdict.tone}>{verdict.badge}</Badge>
            </p>
            {now.record && now.record.length > 0 && (
              <ul className="space-y-1 font-mono text-xs text-muted">
                {now.record.map((e, i) => <li key={i}>step {e.step} · {names.one} · {e.reference}</li>)}
              </ul>
            )}
            <p>{verdict.text}</p>
            <p>
              <b className="text-heading">Safest: {r.safest.map((id) => move(id, r).toLowerCase()).join(", then ")}.</b> {r.why}
            </p>
            <p>
              oncecall {oncecall(r)}.{" "}
              <Link href={`/trace/?id=${r.oncecall.id}`} className="font-semibold text-link underline decoration-accent-line underline-offset-2 hover:decoration-current">
                See its trace
              </Link>
            </p>
            {children}
          </div>
        ) : (
          <p className="mt-2 text-sm leading-relaxed text-muted">Hidden, as it is from a real agent. You see it after your last move.</p>
        )}
        </div>
      </section>
    </div>
  );
}

const primary = "min-h-11 rounded-lg bg-accent px-4 text-sm font-semibold text-on-accent hover:bg-accent-strong";

/** The first round on its own, for the home page. */
export function FirstRound({ round }: { round: Round }) {
  return (
    <Play r={round}>
      <p><ButtonLink href="/decide/#round-2" testid="decide-more">Play the other rounds</ButtonLink></p>
    </Play>
  );
}

/** All rounds in turn, then what the visitor did beside what oncecall did. */
export function DecideGame({ rounds, model }: { rounds: Round[]; model: string }) {
  const [at, setAt] = useState(0);
  const [ends, setEnds] = useState<Record<number, string>>({});
  const title = useRef<HTMLHeadingElement>(null);

  // The home page links to the second round.
  useEffect(() => {
    const n = Number(/^#round-(\d)$/.exec(window.location.hash)?.[1]);
    if (n >= 1 && n <= rounds.length) setAt(n - 1);
  }, [rounds.length]);

  function go(to: number) {
    setAt(to);
    requestAnimationFrame(() => {
      title.current?.focus({ preventScroll: true });
      title.current?.scrollIntoView({ block: "nearest" });
    });
  }

  const r = rounds[at];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 ref={title} tabIndex={-1} className="scroll-mt-20 text-xl font-bold tracking-tight text-heading" data-testid="decide-title">
          {r ? `Round ${at + 1} of ${rounds.length}` : "How you did"}
        </h2>
        <nav aria-label="Rounds" className="flex gap-1.5">
          {rounds.map((_, i) => (
            <button key={i} type="button" onClick={() => go(i)} aria-label={`Round ${i + 1}${ends[i] ? `, ${VERDICT[ends[i]].badge}` : ""}`}
              aria-current={i === at ? "step" : undefined}
              className="size-9 rounded-lg text-sm font-semibold text-body ring-1 ring-inset ring-line-strong hover:bg-accent-soft aria-[current]:bg-accent aria-[current]:text-on-accent">
              {i + 1}
            </button>
          ))}
        </nav>
      </div>
      {r ? (
        <Play key={at} r={r} onEnd={(v) => setEnds((e) => ({ ...e, [at]: v }))}>
          {r.offers === "read_back" && <p>{model}</p>}
          <button type="button" className={primary} data-testid="decide-next" onClick={() => go(at + 1)}>
            {at + 1 < rounds.length ? "Next round" : "See how you did"}
          </button>
        </Play>
      ) : (
        <div className="space-y-4 rounded-2xl border border-line bg-card p-4 shadow-sm sm:p-5" data-testid="decide-summary">
          <ol className="divide-y divide-line text-sm">
            {rounds.map((x, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                <span className="w-full font-semibold text-heading sm:w-56">{i + 1}. {TASK[x.scenario].task}</span>
                <span className="sm:w-48">You: {ends[i] ? <Badge tone={VERDICT[ends[i]].tone}>{VERDICT[ends[i]].badge}</Badge> : "not played"}</span>
                <span className="text-muted">oncecall {oncecall(x)}</span>
              </li>
            ))}
          </ol>
          <p className="text-sm leading-relaxed text-body">{model}</p>
          <p className="text-sm leading-relaxed text-body">
            Every round began with the same message. What makes a retry safe is not a better guess, but what the service
            offers: a key it remembers, or a record you can read.
          </p>
          <div className="flex flex-wrap gap-3">
            <button type="button" className={primary} onClick={() => { setEnds({}); go(0); }}>Play again</button>
            <ButtonLink href="/guide/" variant="secondary">Make a tool safe to retry</ButtonLink>
          </div>
        </div>
      )}
    </div>
  );
}
