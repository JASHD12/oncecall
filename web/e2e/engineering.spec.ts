import { expect, test } from "@playwright/test";
import site from "../data/site.json";

const repo = `${site.project.repository}/blob/main`;

test("inspect each component by keyboard and open its source and test links", async ({ page }) => {
  await page.goto("review/");
  const diagram = page.getByTestId("architecture");
  const detail = diagram.locator("#component-detail");
  await expect(diagram.getByRole("button", { pressed: true })).toContainText("oncecall proxy");

  for (const [label, source, check] of [
    ["Agent", "check/clients.py", "test_world_m1.py"],
    ["MCP server", "world/mcp_server.py", "test_world_mcp.py"],
    ["Service", "world/services.py", "test_world_m1.py"],
    ["Operation store", "core/store.py", "test_core.py"],
    ["Decision log", "core/log.py", "test_core.py"],
    ["Retry checker", "check/mcp_check.py", "test_mcp_check.py"],
    ["oncecall proxy", "proxy/server.py", "test_proxy.py"],
  ]) {
    const button = diagram.getByRole("button", { name: new RegExp(`^${label}`) });
    await button.press("Enter");
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await expect(diagram.getByRole("button", { pressed: true })).toHaveCount(1);
    await expect(detail.getByRole("heading")).toHaveText(label);
    await expect(detail.getByRole("link", { name: /^Source/ })).toHaveAttribute("href", `${repo}/src/oncecall/${source}`);
    await expect(detail.getByRole("link", { name: /^Tests/ })).toHaveAttribute("href", `${repo}/tests/${check}`);
  }
});

test("engineering paths cite stored results and point to reproducible examples", async ({ page }) => {
  await page.goto("review/");
  const { frameworks, replication, overhead } = site;
  const tour = page.getByRole("navigation", { name: "Choose a tour length" });
  for (const duration of [2, 10, 30]) {
    await expect(tour.getByRole("link", { name: new RegExp(`^${duration} minutes`) })).toBeVisible();
  }
  for (const [id, metric, destination] of [
    ["ai", `${frameworks.repeated} of ${frameworks.cases}`, "/trace/?id=rec-pay_invoice-lost_response-keys-none"],
    ["ml", `${replication.repeated} in ${replication.scored}`, "/explore/?repeated=yes&success=yes"],
    ["data", `${replication.repeated_without_protection} of ${replication.without_protection}`, "/explore/?protection=none&compare=1&b_protection=proxy"],
    ["backend", `+${overhead.added_median_ms} ms`, "/trace/?id=rec-pay_invoice-lost_response-neither-oncecall"],
  ]) {
    const card = page.getByTestId(`path-${id}`);
    await expect(card).toContainText(metric);
    await expect(card).toContainText("Limit");
    await expect(card.locator(`a[href$="${destination}"]`)).toBeVisible();
    await expect(card.getByRole("link", { name: "Source" })).toHaveAttribute("href", /\/blob\/main\/src\/oncecall\/.+\.py$/);
    await expect(card.getByRole("link", { name: "Tests" })).toHaveAttribute("href", /\/blob\/main\/tests\/test_.+\.py$/);
  }
});

test("diagram and contribution are usable at 320px", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 680 });
  await page.goto("review/#contribution");
  const note = page.locator("#contribution");
  await expect(note).toContainText("Jashdeep Singh set and reviewed the written plan and task list");
  await expect(note).toContainText("Coding agents wrote the code, tests and documents");
  await expect(note.getByRole("link", { name: "See the README" })).toHaveAttribute("href", `${repo}/README.md#how-this-was-built`);
  await note.getByRole("link", { name: /Data science/ }).click();
  await expect(page.getByTestId("path-data")).toBeInViewport();
  await page.getByTestId("architecture").getByRole("button", { name: /^Retry checker/ }).click();
  await expect(page.locator("#component-detail")).toContainText("configured probe");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});
