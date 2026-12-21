// User journeys 3 to 5 of docs/PLAN.md (B3) in the browser. Journeys 1 and 2 are
// command-line journeys: `make proxy-e2e` and `make proxy-observe-e2e`.
import { expect, test } from "@playwright/test";
import site from "../data/site.json";
import cube from "../data/cube.json";

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
// Paths are relative to E2E_SITE_URL, so the same journeys run at the root of a local
// server, on the Space, and under /oncecall/ on GitHub Pages (space-e2e.yml, T116).

test("every page says it is a research project with simulated services", async ({ page }) => {
  for (const path of ["", "try/", "decide/", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"]) {
    await page.goto(path);
    await expect(page.getByTestId("notice")).toContainText("Research project");
  }
});

test("journey 3: a team reads the audit and the guarantee table", async ({ page }) => {
  await page.goto("results/");
  const s = site.audit.summary;
  await expect(page.getByTestId("audit-summary")).toContainText(`${s.targets} servers, ${s.cases} write-tool cases`);
  for (const r of site.audit.servers) {
    const row = page.getByTestId("audit-chart").getByRole("listitem").filter({ hasText: r.short });
    await expect(row).toContainText(`${r.repeated} of ${r.cases}`);
  }
  // The table behind the drawing: every case, sorted by its heading.
  await page.getByText(`All ${s.cases} cases as a table`).click();
  const cases = page.getByRole("region", { name: `All ${s.cases} cases as a table` });
  await expect(cases.locator("tbody tr")).toHaveCount(s.cases);
  await cases.getByRole("button", { name: "Sent again directly" }).click();
  await expect(cases.locator("tbody tr").first()).toContainText("repeats");
  await expect(cases.locator("th[aria-sort=ascending]")).toHaveText(/Sent again directly/);
  await page.getByRole("link", { name: "Method and limits" }).click();
  await expect(page.getByText("If the service offers neither")).toBeVisible();
  // T189: the table "What each tool checks", one row per tool in site.json.
  const table = page.getByTestId("neighbours");
  await expect(table.locator("tbody tr")).toHaveCount(site.neighbours.rows.length);
  for (const r of site.neighbours.rows) {
    await expect(table.getByRole("cell", { name: r.name, exact: true })).toBeVisible();
  }
});

test("journey 4: a visitor sees two payments, switches oncecall on, sees one", async ({ page }) => {
  await page.goto("playground/");
  await page.locator("select[name=scenario]").selectOption("pay_invoice");
  await page.locator("select[name=fault]").selectOption("lost_response");
  await page.locator("select[name=offers]").selectOption("keys");
  await page.locator("select[name=protection]").selectOption("none");
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("verdict")).toContainText("2 times");
  await page.locator("select[name=protection]").selectOption("oncecall");
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
  // The run has a shareable trace page.
  await page.getByRole("link", { name: /\/trace\/\?id=/ }).click();
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
});

test("journey 5: a researcher downloads results and a trace with the licence", async ({ page, request }) => {
  await page.goto("results/");
  await expect(page.getByTestId("licence")).toContainText("CC BY 4.0");
  await expect(page.getByTestId("dataset-link")).toHaveAttribute("href", site.project.dataset);
  const link = page.getByRole("link", { name: "audit (JSON)" });
  const audit = await (await request.get((await link.getAttribute("href"))!)).json();
  expect(audit.round).toBe(site.audit.round);
  const index = await (await request.get(`${API}/api/results`)).json();
  expect(index.licence).toContain("CC BY 4.0");
  const libs = await (await request.get(`${API}/api/results/libraries`)).json();
  for (const row of libs) expect(row.adapter).toMatch(/^(library [A-Z]|reference)/);
  const run = await (await request.post(`${API}/api/playground`, { data: { fault: "lost_response" } })).json();
  const trace = await (await request.get(`${API}/api/traces/${run.id}`)).json();
  expect(trace.effects).toBe(run.effects);
});

const LIVE = process.env.E2E_LIVE === "1";

test("the live model is off unless a deployment turns it on", async ({ page, request }) => {
  test.skip(LIVE, "this run has the stub model on");
  await page.goto("playground/");
  await expect(page.getByRole("button", { name: "Run" }).first()).toBeVisible();
  await expect(page.getByTestId("live-switch")).toHaveCount(0);
  const r = await request.post(`${API}/api/playground`, { data: { live: true } });
  expect(r.status()).toBe(503);
});

test("the 60-second demo: two payments, then one, then held", async ({ page }) => {
  await page.goto("");
  await page.getByTestId("start-tour").click();
  await page.getByRole("button", { name: "Run all three" }).click();
  await expect(page.getByTestId("step-1").getByTestId("effects")).toHaveText("Payments made: 2");
  await expect(page.getByTestId("step-2").getByTestId("effects")).toHaveText("Payments made: 1");
  await expect(page.getByTestId("step-3").getByTestId("effects")).toHaveText("Payments made: 1");
  await expect(page.getByTestId("step-3")).toContainText("Held");
  await expect(page.getByTestId("step-2").getByTestId("effects")).toHaveAttribute("data-state", "confirmed");
  await expect(page.getByTestId("step-3").getByTestId("effects")).toHaveAttribute("data-state", "held");
});

test("a practice sandbox gives one command that reaches a simulated MCP server", async ({ page, request }) => {
  await page.goto("playground/");
  await page.getByTestId("practice-new").click();
  const command = page.getByTestId("practice-command");
  await expect(command).toContainText("--preset payments");
  const text = (await command.textContent()) ?? "";
  const url = text.match(/--url (\S+)/)?.[1] ?? "";
  expect(url).toMatch(/\/practice\/[0-9a-f]{16}\/payments\/keys\/mcp$/);
  const init = {
    jsonrpc: "2.0", id: 1, method: "initialize",
    params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "e2e", version: "0" } },
  };
  const r = await request.post(url, {
    data: init,
    headers: { Accept: "application/json, text/event-stream" },
  });
  expect(r.status()).toBe(200);
});

test("the explorer looks up a cell: all episodes, then one framework and no protection", async ({ page }) => {
  await page.goto("explore/");
  await expect(page.getByTestId("cell-n")).toHaveText(String(site.replication.scored));
  await expect(page.getByTestId("cell-repeated")).toContainText(`${site.replication.repeated} (`);
  await page.getByTestId("dim-2").selectOption("langgraph");
  await page.getByTestId("dim-4").selectOption("none");
  const key = `*|*|langgraph|*|none|*`;
  await expect(page.getByTestId("cell-n")).toHaveText(String((cube.cells as Record<string, { n: number }>)[key].n));
});

test("live mode with the stub model: the switch, a run, and the tour's fourth step", async ({ page }) => {
  test.skip(!LIVE, "needs E2E_LIVE=1 (the scripted stub model)");
  await page.goto("playground/");
  await expect(page.getByTestId("live-switch")).toContainText("runs left today");
  await page.getByTestId("live-switch").locator("input").check();
  await page.locator("select[name=fault]").selectOption("lost_response");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByTestId("verdict")).toContainText("2 times");
  await expect(page.getByTestId("trace")).toContainText("Live model");
  await page.goto("tour/");
  await page.getByTestId("step-4").getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("step-4").getByTestId("effects")).toHaveText("Payments made: 2");
});
