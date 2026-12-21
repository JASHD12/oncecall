import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

import recordings from "../data/recorded.json";
import { events, explanation, outcome } from "../components/TraceEvents";
import type { TraceData } from "../components/Trace";

test("the inspector preserves both ordered streams in every recorded scenario", () => {
  const traces = Object.values(recordings.runs) as unknown as TraceData[];
  expect(traces.length).toBe(126);
  for (const t of traces) {
    const ordered = events(t).map(e => e.raw);
    expect(ordered.filter(item => t.steps.includes(item as TraceData["steps"][number])), t.id).toEqual(t.steps);
    expect(ordered.filter(item => t.decisions.includes(item)), t.id).toEqual(t.decisions);
    expect(ordered, t.id).toHaveLength(t.steps.length + t.decisions.length);
    if (t.steps.some(step => step.event === "refused")) expect(outcome(t), t.id).toBe("held");
  }
});

test("a look-up that found nothing is told as a second send, not as a found action", () => {
  const t = (recordings.runs as unknown as Record<string, TraceData>)["pay_invoice|timeout_before_commit|read_back|oncecall"];
  expect(explanation(t)).toContain("found nothing");
  expect(events(t).map(e => e.label)).toEqual(
    ["Call", "Claimed", "Sent", "Reply failed", "Ambiguous", "Looked up, sent again", "Answered", "Done"]);
});

const duplicate = "rec-pay_invoice-lost_response-keys-none";
const held = "rec-pay_invoice-lost_response-neither-oncecall";

test("the default recording plays, pauses, steps and exports the original trace", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await page.goto("trace/");
  const position = page.getByTestId("position");
  const events = page.getByTestId("trace-event");
  await expect(page.getByTestId("outcome")).toHaveAttribute("data-state", "repeated");
  await expect(position).toHaveText("1 / 4");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(position).toHaveText("2 / 4");
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await page.getByRole("button", { name: "Restart" }).click();
  await expect(position).toHaveText("1 / 4");
  await page.getByRole("button", { name: "Step", exact: true }).click();
  await expect(page.getByTestId("event-detail")).toContainText("Reply failed");
  await events.last().click();
  await expect(events.last()).toHaveAttribute("aria-current", "step");
  await expect(page.getByRole("button", { name: "Step", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Copy link" }).click();
  const link = page.getByLabel("Share link");
  await expect(link).toHaveValue(new RegExp("/trace/\\?id=" + duplicate + "&step=4$"));
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download JSON" }).click(),
  ]);
  const run = JSON.parse(readFileSync(await file.path(), "utf8"));
  expect(run.id).toBe(duplicate);
  expect(run.steps).toHaveLength(4);
  expect(run.ground_truth).toHaveLength(2);
  await page.goto(await link.inputValue());
  await expect(position).toHaveText("4 / 4");
});

test("expired links visibly fall back, held and confirmed both show a single service effect", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.route("**/api/traces/expired", route => route.fulfill({ status: 404, json: {} }));
  await page.goto("trace/?id=expired&step=2");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Showing a recorded duplicate payment");
  await expect(page.getByTestId("position")).toHaveText("1 / 4");
  await page.getByRole("link", { name: "Confirmed with a key" }).click();
  await expect(page.getByTestId("outcome")).toHaveAttribute("data-state", "confirmed");
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
  await page.getByRole("link", { name: "Held for review" }).click();
  await expect(page.getByTestId("outcome")).toHaveAttribute("data-state", "held");
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: /Proxy: Unknown/ }).click();
  await expect(page.getByTestId("event-detail")).toContainText("no key, no read-back");
  await page.getByText(/Proxy decision log/).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test("paired recordings vary only protection and show failures even with protection", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  const posts: string[] = [];
  page.on("request", r => { if (r.method() === "POST") posts.push(r.url()); });
  await page.goto("playground/");
  const pair = page.getByTestId("comparison").getByRole("link");
  await expect(pair.first()).toHaveAttribute("href", new RegExp(duplicate + "$"));
  await expect(pair.last()).toHaveAttribute("data-state", "confirmed");
  await page.locator("select[name=offers]").selectOption("neither");
  await expect(pair.last()).toHaveAttribute("href", new RegExp(held + "$"));
  await expect(pair.last()).toHaveAttribute("data-state", "held");
  await page.locator("select[name=fault]").selectOption("duplicate_delivery");
  await page.locator("select[name=scenario]").selectOption("send_email");
  await expect(pair.first()).toHaveAttribute("href", /rec-send_email-duplicate_delivery-neither-none$/);
  await expect(pair.last()).toHaveAttribute("href", /rec-send_email-duplicate_delivery-neither-oncecall$/);
  await expect(pair.first()).toHaveAttribute("data-state", "repeated");
  await expect(pair.last()).toHaveAttribute("data-state", "repeated");
  expect(posts).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test("a live model selection hides the scripted comparison without making a model request", async ({ page }) => {
  const requests: string[] = [];
  await page.route("**/api/health", route => route.fulfill({ json: {} }));
  await page.route("**/api/playground/options", route => route.fulfill({ json: {
    scenario: ["pay_invoice"], fault: ["lost_response"], offers: ["keys"], protection: ["none", "oncecall"],
    live: true, live_model: "fixture", live_runs_left: 2,
  } }));
  await page.route("**/api/playground", route => { requests.push(route.request().method()); return route.abort(); });
  await page.goto("playground/");
  const toggle = page.getByTestId("live-switch").getByRole("checkbox");
  await toggle.check();
  await expect(page.getByTestId("comparison")).toHaveCount(0);
  await expect(page.getByText(/The model chooses whether to retry/)).toBeVisible();
  await toggle.uncheck();
  await expect(page.getByTestId("comparison").getByRole("link")).toHaveCount(2);
  expect(requests).toEqual([]);
});
