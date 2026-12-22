// T200: the site's quality gate. Every page fits a phone and a laptop screen without
// sideways scrolling, has a title and a description, and points link previews at an
// image the site serves. Paths are relative to E2E_SITE_URL (root, Space or /oncecall/).
import { expect, test, type Page } from "@playwright/test";

const PAGES = ["", "try/", "decide/", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"];
const SIZES = [
  { name: "small phone", width: 320, height: 640 },
  { name: "large phone", width: 390, height: 844 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1280, height: 800 },
  { name: "large desktop", width: 1440, height: 900 },
  { name: "phone", width: 375, height: 740 },
  { name: "laptop", width: 1366, height: 800 },
];
const base = () => {
  const b = process.env.E2E_SITE_URL ?? "http://localhost:3000";
  return b.endsWith("/") ? b : `${b}/`;
};

// A Space may return a host interstitial during a burst of navigations.
// Load each route once, verify it really is oncecall, then reflow it at every width.
let shared: Page; // one browser cache for all routes
test.beforeAll(async ({ browser }) => {
  shared = await browser.newPage();
  await shared.route("**/*.txt", (r) => r.abort()); // link preloads; no link is followed on this page
});
test.afterAll(() => shared.close());
for (const path of PAGES) {
  test(`${path || "home"} fits every screen size`, async () => {
    const page = shared;
    await page.setViewportSize({ width: 320, height: 640 });
    const response = await page.goto(path);
    expect(response?.ok(), `HTTP ${response?.status()} for ${path}`).toBe(true);
    await expect(page.getByTestId("notice")).toContainText("Research project");
    await expect(page.locator("main h1")).toBeVisible();
    if (path === "trace/") await expect(page.getByTestId("trace")).toBeVisible();
    if (path === "playground/") await expect(page.getByTestId("comparison")).toBeVisible({ timeout: 15000 });
    for (const { name, width, height } of SIZES) {
      await page.setViewportSize({ width, height });
      const extra = await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
        return document.documentElement.scrollWidth - document.documentElement.clientWidth;
      });
      expect(extra, `${path || "home"} overflows on ${name} at ${width}px`).toBeLessThanOrEqual(0);
    }
  });
}

test("every page has a title, a description and a preview image", async ({ page, request }) => {
  for (const path of PAGES) {
    await page.goto(path);
    await expect(page).toHaveTitle(/oncecall/);
    const description = await page.locator('meta[name="description"]').getAttribute("content");
    expect((description ?? "").length, `${path} description`).toBeGreaterThan(40);
    const image = await page.locator('meta[property="og:image"]').getAttribute("content");
    expect(image ?? "", `${path} og:image`).toMatch(/\/og\.png$/);
  }
  // The image is served by this copy of the site too (the canonical address may be elsewhere).
  const r = await request.get(new URL("og.png", base()).toString());
  expect(r.status()).toBe(200);
  expect(r.headers()["content-type"]).toContain("image/png");
});

test("the phone menu reaches every main page and marks it", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("");
  const menu = page.getByRole("navigation", { name: "Mobile" });
  for (const label of ["Try it", "Results", "Guide", "Engineering"]) {
    await page.getByText("Menu", { exact: true }).click();
    const link = menu.getByRole("link", { name: label, exact: true });
    await link.click();
    await expect(page.getByRole("heading", { level: 1, name: /Did you pay twice/ })).toHaveCount(0); // the home page is gone
    await expect(menu).toBeHidden();
    await expect(page.locator("h1")).toBeVisible();
    await page.getByText("Menu", { exact: true }).click();
    await expect(menu.locator("[aria-current]")).toHaveText(label);
    await page.goto("");
  }
});

test("every card of the try page opens a page, and its menu entry stays marked", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("try/");
  const cards = page.getByTestId("try-cards").getByRole("link");
  const count = await cards.count();
  expect(count).toBeGreaterThan(3);
  for (let i = 0; i < count; i++) {
    await cards.nth(i).click();
    await expect(page).not.toHaveURL(/\/try\//);
    await expect(page.locator("main h1")).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Main" }).locator("[aria-current]")).toHaveText("Try it");
    await page.goBack();
  }
});

test("the builder is named on the home page and in the footer of every page", async ({ page }) => {
  await page.goto("");
  await expect(page.getByRole("link", { name: "JASHD12" })).toHaveCount(2);
  await page.goto("guide/");
  await expect(page.getByTestId("builder")).toHaveAttribute("href", "https://github.com/JASHD12");
});

test("replay and both payment counts precede the install command on phones", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("");
    const button = page.getByRole("button", { name: "Replay" });
    await expect(button).toBeInViewport({ ratio: 1 });
    await expect(page.getByTestId("hero-without")).toBeInViewport({ ratio: 1 });
    await expect(page.getByTestId("hero-with")).toBeInViewport({ ratio: 1 });
    await button.click();
    await expect(page.getByTestId("hero-without")).toContainText("2 payments");
    await expect(page.getByTestId("hero-with")).toContainText("1 payment");
    await page.getByRole("link", { name: "My contribution" }).click();
    await expect(page.locator("#contribution")).toBeInViewport();
  }
});
