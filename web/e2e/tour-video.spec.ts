// T179: the tour as a 60-second video for the launch posts, made by this journey and
// never edited by hand. `make tour-video` runs it against the local site and API (real
// simulated runs, not recordings) and saves the video to $TOUR_VIDEO_OUT.
import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { expect as base, test } from "@playwright/test";

test.skip(process.env.TOUR_VIDEO !== "1", "runs with TOUR_VIDEO=1 (make tour-video)");
test.describe.configure({ timeout: 120_000 });
const expect = base.configure({ timeout: 15_000 });
const SIZE = { width: 1280, height: 720 };

test("tour video", async ({ browser }) => {
  const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: "test-results/tour-video", size: SIZE } });
  const page = await context.newPage();
  const start = Date.now();
  // Fixed pauses so a viewer can read each screen; the timings do not change a result.
  const hold = (ms: number) => page.waitForTimeout(ms);

  await page.goto("/tour/");
  await expect(page.getByRole("heading", { name: "The 60-second demo" })).toBeVisible();
  await hold(4_000);
  await page.getByRole("button", { name: "Run all three" }).click();
  await expect(page.getByTestId("step-3").getByTestId("effects")).toContainText("Payments made:");
  await expect(page.getByTestId("step-1").getByTestId("effects")).toContainText("Payments made: 2");
  await expect(page.getByTestId("step-2").getByTestId("effects")).toContainText("Payments made: 1");
  await expect(page.getByTestId("step-1").getByTestId("recorded")).toHaveCount(0); // a real run
  await page.getByTestId("step-3").scrollIntoViewIfNeeded();
  await hold(12_000);
  await page.getByTestId("step-1").getByRole("link", { name: "Step by step" }).click();
  await page.waitForURL(/\/trace\/\?id=/);
  await expect(page.getByTestId("verdict")).toContainText("2 times");
  await hold(7_000);
  await page.mouse.wheel(0, 500);
  await hold(5_000);
  await page.goto("/results/");
  await hold(7_000);
  await page.mouse.wheel(0, 600);
  await hold(Math.max(3_000, 56_000 - (Date.now() - start)));

  const seconds = (Date.now() - start) / 1000;
  expect(seconds).toBeGreaterThan(50);
  expect(seconds).toBeLessThan(65);
  const video = page.video();
  await context.close();
  const out = process.env.TOUR_VIDEO_OUT;
  if (video && out) {
    mkdirSync(dirname(out), { recursive: true });
    await video.saveAs(out);
  }
});
