import { expect, test } from "@playwright/test";

// Exercise the actual production export on a loopback server without submitting
// simulations or depending on the Space being awake during deployment.
const origin = process.env.E2E_PAGES_ORIGIN;
test.skip(!origin, "Only the Cloudflare root export sets E2E_PAGES_ORIGIN");

test("the root export serves deep links, chunks and the correct preview image", async ({ page, request }) => {
  await page.route("**/api/**", route => route.abort());
  for (const path of ["", "tour/", "playground/", "trace/", "results/", "review/", "method/", "guide/", "explore/"]) {
    const response = await page.goto(path);
    expect(response?.status(), path).toBe(200);
    await expect(page.getByTestId("notice")).toContainText("Research project");
    await expect(page.locator("main h1")).toBeVisible();
    for (const selector of ['meta[property="og:image"]', 'meta[name="twitter:image"]']) {
      await expect(page.locator(selector)).toHaveAttribute("content", origin + "/og.png");
    }
    await expect(page.locator('script[src^="/_next/"]').first()).toBeAttached();
    await expect(page.locator('[src^="/oncecall/"], [href^="/oncecall/"]')).toHaveCount(0);
  }
  const image = await request.get("og.png");
  expect(image.headers()["content-type"]).toMatch(/^image\/png/);
});

test("recorded payments and trace steps work before any API response", async ({ page }) => {
  await page.route("**/api/**", route => route.abort());
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("");
  await expect(page.getByTestId("hero-without")).toContainText("2 payments");
  await expect(page.getByTestId("hero-with")).toContainText("1 payment");
  await page.getByRole("button", { name: "Replay", exact: true }).click();
  await page.getByTestId("hero-without").click();
  await expect(page).toHaveURL(/\/trace\/\?id=rec-pay_invoice-lost_response-keys-none$/);
  await expect(page.getByTestId("position")).toHaveText("1 / 4");
  await page.getByRole("button", { name: "Step", exact: true }).click();
  await expect(page.getByTestId("position")).toHaveText("2 / 4");
  await page.goto("trace/?id=rec-pay_invoice-lost_response-keys-none&step=3");
  await expect(page.getByTestId("position")).toHaveText("3 / 4");
});

test("the tour probes the configured Space and still works when it sleeps", async ({ page }) => {
  const requests: string[] = [];
  await page.route("**/api/**", route => {
    requests.push(route.request().url());
    return route.abort();
  });
  await page.goto("tour/");
  await expect(page.getByTestId("api-state")).toContainText("waking");
  expect(requests).toContain(process.env.E2E_API_URL + "/api/health");
  for (const [i, count] of [2, 1, 1].entries()) {
    const step = page.getByTestId(`step-${i + 1}`);
    await expect(step.getByTestId("effects")).toContainText(`Payments made: ${count}`);
    await expect(step.getByTestId("recorded")).toBeVisible();
  }
});
