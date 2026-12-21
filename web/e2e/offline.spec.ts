// T185: the site while the API sleeps. `E2E_OFFLINE=1 scripts/web_e2e.sh` serves only the
// static export, under a path as GitHub Pages does, with an API address that accepts
// connections and never answers (a Space that is waking). Paths are relative to that path.
import { expect as base, test } from "@playwright/test";

test.skip(process.env.E2E_OFFLINE !== "1", "runs with E2E_OFFLINE=1 (scripts/web_e2e.sh)");
test.describe.configure({ timeout: 60_000 });
// The page waits a few seconds for the API before it says the demo is waking.
const expect = base.configure({ timeout: 15_000 });

test("with the API stopped every page loads", async ({ page }) => {
  for (const path of ["", "try/", "decide/", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"]) {
    await page.goto(path);
    await expect(page.getByTestId("notice")).toContainText("Research project");
  }
});

test("with the API stopped the tour plays its recorded runs", async ({ page }) => {
  await page.goto("tour/");
  await expect(page.getByTestId("api-state")).toContainText("The live demo is waking");
  await page.getByRole("button", { name: "Run all three" }).click();
  await expect(page.getByTestId("step-1").getByTestId("effects")).toContainText("Payments made: 2");
  await expect(page.getByTestId("step-2").getByTestId("effects")).toContainText("Payments made: 1");
  await expect(page.getByTestId("step-3").getByTestId("effects")).toContainText("Payments made:");
  for (const i of [1, 2, 3]) await expect(page.getByTestId(`step-${i}`).getByTestId("recorded")).toBeVisible();
  await expect(page.getByTestId("step-4")).toHaveCount(0);
  // The recorded run has its own trace page, served from the site.
  await page.getByTestId("step-1").getByRole("link", { name: "Step by step" }).click();
  await page.waitForURL(/\/trace\/\?id=rec-/);
  await expect(page.getByTestId("recorded")).toBeVisible();
  await expect(page.getByTestId("verdict")).toContainText("2 times");
});

test("with the API stopped the playground plays recorded runs", async ({ page }) => {
  await page.goto("playground/");
  await expect(page.getByTestId("api-state")).toContainText("The live demo is waking");
  await page.locator("select[name=fault]").selectOption("lost_response");
  await page.locator("select[name=protection]").selectOption("oncecall");
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
  await expect(page.getByTestId("recorded")).toBeVisible();
  await expect(page.getByTestId("practice-new")).toHaveCount(0);
  await expect(page.getByTestId("live-switch")).toHaveCount(0);
});
