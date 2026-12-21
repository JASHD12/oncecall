import type { Step, TraceData } from "./Trace";

export const OUTCOMES = {
  held: { title: "Held for human review", style: "bg-held-soft text-held border-held-line" },
  repeated: { title: "Duplicated", style: "bg-repeat-soft text-repeat border-repeat-line" },
  confirmed: { title: "Confirmed once", style: "bg-once-soft text-once border-once-line" },
  none: { title: "No effect", style: "bg-subtle text-body border-line-strong" },
  unconfirmed: { title: "Unconfirmed", style: "bg-held-soft text-held border-held-line" },
};

export function outcome(t: TraceData) {
  if (t.effects > 1) return "repeated";
  if (t.steps.some(s => s.actor === "oncecall" && s.event === "refused") ||
      t.decisions.some(d => d.state === "unknown")) return "held";
  if (!t.effects) return "none";
  return t.agent_saw.includes("success") ? "confirmed" : "unconfirmed";
}

export function explanation(t: TraceData): string {
  switch (outcome(t)) {
    case "held":
      return "The proxy could not verify the outcome. It held the call for a person to check. Only the simulator can see the final effect count.";
    case "repeated":
      return t.choice.fault === "duplicate_delivery"
        ? "The service applied a duplicate delivery. A proxy alone cannot deduplicate deliveries inside the service."
        : "The first action took effect despite the error. A retry applied the action again.";
    case "none":
      return "The simulated service has no record of an effect for this task.";
    case "unconfirmed":
      return "The simulator recorded an effect, but the agent never received confirmation.";
    case "confirmed":
      if (t.choice.fault === "none") return "The service acknowledged the original call.";
      if (t.choice.protection === "oncecall") {
        if (t.choice.fault === "timeout_before_commit") {
          return t.choice.offers === "keys"
            ? "The first call never took effect. The proxy sent it again with the same key, so a repeat was impossible either way."
            : "The proxy looked in the service record, found nothing, and sent the call again.";
        }
        if (t.choice.offers === "keys") return "The service uses the same key to recognise a repeated request.";
        if (t.choice.offers === "read_back") return "The proxy checked the service record and found the original action.";
      }
      return "The agent received confirmation and the service recorded a single effect.";
  }
}

export const lanes = ["Agent", "Proxy", "Service"] as const;
export type InspectorEvent = {
  lane: typeof lanes[number];
  label: string;
  detail: string;
  raw: Step | Record<string, unknown>;
};

function stepEvent(step: Step): InspectorEvent {
  const effects = step.effects_now;
  if (step.actor === "service") {
    const failed = step.event === "failed";
    const detail = effects === 0
      ? "No new effect was visible during this attempt. A late commit can still appear in the final record."
      : effects === undefined ? "" : `The service recorded ${effects} new effect${effects === 1 ? "" : "s"} during this attempt.`;
    return {
      raw: step, lane: "Service", label: failed ? "Reply failed" : "Answered",
      detail: [failed ? "This attempt returned an error." : "This attempt returned a response.", detail].join(" "),
    };
  }
  if (step.actor === "oncecall") {
    return { raw: step, lane: "Proxy", label: "Held", detail: "The agent received a refusal. A person must check what happened before trying again." };
  }
  const retry = (step.attempt ?? 1) > 1;
  return { raw: step, lane: "Agent", label: step.event === "calls" ? (retry ? "Retry" : "Call") : step.event,
    detail: step.event === "calls" ? (retry ? "The agent sent the same request again." : "The agent requested a tool action.") : step.detail ?? step.event };
}

const DECISIONS: Record<string, string> = {
  claimed: "The proxy reserved the operation key to coordinate calls for this task.",
  sent: "The proxy marked the operation as sent before contacting the service.",
  ambiguous: "The proxy cannot tell from the error whether the action went through.",
  resend_after_read_back: "The look-up found nothing, so the proxy sent the call again.",
  done: "The proxy stored the confirmed response so a later request can reuse it.",
  unknown: "The proxy could neither retry safely nor verify the result. It marked the operation as unknown.",
};

const LABELS: Record<string, string> = { resend_after_read_back: "Looked up, sent again" };

/**
 * The simulator stores two sequences, not timestamps. For a single protected call,
 * protocol.call logs claimed and sent before Send, ambiguous on failure, a second
 * send before it happens, then a terminal decision before a refusal. Keep unfamiliar or multi-call traces in
 * their original order with their decision log separate.
 */
export function events(t: TraceData): InspectorEvent[] {
  const steps = t.steps.map(stepEvent);
  const names = t.decisions.map(d => d.event).join(",");
  if (!["claimed,sent,done", "claimed,sent,ambiguous,done", "claimed,sent,ambiguous,unknown",
    "claimed,sent,ambiguous,resend_after_read_back,done"].includes(names)
    || steps[0]?.label !== "Call" || steps.filter(s => s.lane === "Agent").length !== 1
    || steps[1]?.lane !== "Service") return steps;

  const decisions = t.decisions.map((raw): InspectorEvent => {
    const name = String(raw.event);
    return { raw, lane: "Proxy", label: LABELS[name] ?? name.charAt(0).toUpperCase() + name.slice(1), detail: DECISIONS[name] };
  });
  const result = [steps[0], decisions[0], decisions[1], steps[1]];
  result.push(...decisions.slice(2, -1));
  result.push(...steps.slice(2).filter(s => s.lane === "Service"), decisions[decisions.length - 1]);
  return result.concat(steps.slice(2).filter(s => s.lane === "Proxy"));
}
