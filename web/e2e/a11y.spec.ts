// T209: no accessibility violation that axe can find, on any page, on a phone and a
// laptop, in light and in dark. It runs in the offline suite that CI uses.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const PAGES = ["", "try/", "decide/", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"];

// Each page is loaded once, in one browser whose cache is kept, and checked at every width
// in both schemes: the Space's host answers 429 to a long burst of requests.
test.describe("axe finds no violation", () => {
  let page: Page;
  test.beforeAll(async ({ browser }) => {
    page = await (await browser.newContext({ reducedMotion: "reduce" })).newPage(); // axe needs a context
    await page.route("**/*.txt", (r) => r.abort()); // link preloads; no link is followed here
  });
  test.afterAll(() => page.context().close());
  for (const path of PAGES) {
    test(`on ${path || "home"}`, async () => {
      test.slow();
      const response = await page.goto(path);
      expect(response?.ok(), `HTTP ${response?.status()} for ${path}`).toBe(true);
      await expect(page.locator("main h1")).toBeVisible();
      if (path === "playground/") await expect(page.getByTestId("comparison")).toBeVisible({ timeout: 15_000 });
      if (path === "trace/") await expect(page.getByTestId("trace")).toBeVisible();
      // A colour that is still changing from light to dark is no finding.
      await page.addStyleTag({ content: "*, *::before, *::after { transition: none !important; }" });
      for (const scheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
        for (const width of [390, 1280]) {
          await page.setViewportSize({ width, height: 844 });
          const { violations } = await new AxeBuilder({ page }).analyze();
          const found = violations.flatMap(v => v.nodes.map(n => `${v.id}: ${n.target.join(" ")} ${n.failureSummary?.split("\n")[1] ?? ""}`));
          expect(found, `${path || "home"} at ${width}px in ${scheme}`).toEqual([]);
        }
      }
    });
  }
});

test("the theme button steps through system, light and dark, and the choice is kept", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("");
  const button = page.getByTestId("theme");
  const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await expect(button).toHaveText("Theme: system");
  const light = await background();
  await button.click();
  await expect(button).toHaveText("Theme: light");
  await button.click();
  await expect(button).toHaveText("Theme: dark");
  const dark = await background();
  expect(dark).not.toBe(light);
  await page.goto("guide/");
  await expect(button).toHaveText("Theme: dark");
  expect(await background()).toBe(dark);
  await button.click();
  await expect(button).toHaveText("Theme: system");
  expect(await background()).toBe(light);
});
