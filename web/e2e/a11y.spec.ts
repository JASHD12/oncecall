// T209: no accessibility violation that axe can find, on any page, on a phone and a
// laptop, in light and in dark. It runs in the offline suite that CI uses.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const PAGES = ["", "try/", "decide/", "tour/", "results/", "explore/", "playground/", "trace/", "method/", "review/", "guide/"];

for (const scheme of ["light", "dark"] as const) {
  for (const path of PAGES) {
    test(`${path || "home"} has no axe violation in ${scheme}`, async ({ page }) => {
      test.slow();
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
      for (const width of [390, 1280]) {
        await page.setViewportSize({ width, height: 844 });
        await page.goto(path);
        await expect(page.locator("main h1")).toBeVisible();
        if (path === "playground/") await expect(page.getByTestId("comparison")).toBeVisible({ timeout: 15_000 });
        if (path === "trace/") await expect(page.getByTestId("trace")).toBeVisible();
        const { violations } = await new AxeBuilder({ page }).analyze();
        const found = violations.flatMap(v => v.nodes.map(n => `${v.id}: ${n.target.join(" ")} ${n.failureSummary?.split("\n")[1] ?? ""}`));
        expect(found, `${path || "home"} at ${width}px`).toEqual([]);
      }
    });
  }
}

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
