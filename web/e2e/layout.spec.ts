// T200: the site's quality gate. Every page fits a phone and a laptop screen without
// sideways scrolling, has a title and a description, and points link previews at an
// image the site serves. Paths are relative to E2E_SITE_URL (root, Space or /oncecall/).
import { expect, test } from "@playwright/test";

const PAGES = ["", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"];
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

for (const size of SIZES) {
  test(`no page scrolls sideways on a ${size.name}`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height });
    for (const path of PAGES) {
      await page.goto(path);
      await page.waitForTimeout(500);
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(extra, `${path || "home"} is ${extra}px wider than the screen`).toBeLessThanOrEqual(0);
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

test("the phone menu reaches every main page", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("");
  for (const label of ["Demo", "Results", "Playground", "Guide", "Engineering"]) {
    await page.getByText("Menu", { exact: true }).click();
    await page.getByRole("navigation", { name: "Mobile" }).getByRole("link", { name: label, exact: true }).click();
    await expect(page.locator("h1")).toBeVisible();
    await page.goto("");
  }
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
