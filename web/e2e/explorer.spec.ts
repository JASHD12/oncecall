import { expect, test } from "@playwright/test";
import cube from "../data/cube.json";
import site from "../data/site.json";

const cells = cube.cells as Record<string, { n: number; low: number; high: number; success: number }>;
const pct = (value: number) => `${Number((value * 100).toFixed(2))}%`;

test("every scored episode can be reached in order, 10 per page", async ({ page }) => {
  await page.goto("explore/");
  await expect(page.getByRole("button", { name: "Copy share link" })).toBeEnabled();
  const ids = page.getByTestId("episode").locator("code");
  const next = page.getByRole("button", { name: "Next", exact: true });
  for (let start = 0; start < cube.episodes.length; start += 10) {
    if (start) await next.click();
    await expect(ids).toHaveText(cube.episodes.slice(start, start + 10).map((e) => e.id));
  }
  await expect(next).toBeDisabled();
  await page.reload();
  await expect(ids.last()).toHaveText(cube.episodes.at(-1)!.id);
  await page.getByRole("button", { name: "Previous" }).click();
  await expect(next).toBeEnabled();
  await page.getByLabel("Go to page").selectOption("1");
  await expect(ids.first()).toHaveText(cube.episodes[0].id);
});

test("episode search and outcome filters leave all group statistics intact", async ({ page }) => {
  const sample = cube.episodes.find((e) => e.repeated && e.success)!;
  await page.goto("explore/?page=99");
  await expect(page.getByLabel("Go to page")).toHaveValue(String(Math.ceil(cube.episodes.length / 10)));
  const results = page.getByTestId("episode");
  const search = page.getByRole("searchbox", { name: "Search episode ID" });
  await search.fill(sample.id.toUpperCase());
  await page.getByRole("combobox", { name: "Repeated effect", exact: true }).selectOption("yes");
  await page.getByRole("combobox", { name: "Benchmark success", exact: true }).selectOption("yes");
  await expect(results).toHaveCount(1);
  await expect(results).toContainText(sample.id);
  await expect(results).toContainText("Repeated");
  await expect(results).toContainText("Passed");
  await expect(page.getByLabel("Go to page")).toHaveValue("1");
  await page.reload();
  await expect(search).toHaveValue(sample.id.toUpperCase());
  await expect(results).toHaveCount(1);
  await page.getByRole("combobox", { name: "Benchmark success", exact: true }).selectOption("no");
  await expect(page.getByText("No matching episodes")).toBeVisible();
  await expect(page.getByTestId("cell-n")).toHaveText(String(site.replication.scored));
  await page.getByRole("button", { name: "Clear list filters" }).click();
  await expect(results).toHaveCount(10);
});

test("six dimensions, comparison and selected episode group survive sharing under the site base path", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", { value: {
      writeText: async (value: string) => { document.body.dataset.shared = value; },
    } });
  });
  await page.goto("explore/");
  await expect(page.getByRole("button", { name: "Copy share link" })).toBeEnabled();
  const pick = cube.episodes.find((e) => e.repeated)!.dims;
  for (const [i, value] of pick.entries()) await page.getByTestId(`dim-${i}`).selectOption(value);
  await page.getByRole("button", { name: "Compare groups" }).click();
  const other = pick.map((v, i) => i === 4 ? "proxy" : v);
  await page.getByTestId("b-dim-4").selectOption("proxy");
  await page.getByRole("button", { name: "View group B" }).click();
  await page.getByRole("button", { name: "Copy share link" }).click();
  await expect(page.locator("body")).toHaveAttribute("data-shared", page.url());
  await page.reload();
  await expect(page.getByRole("button", { name: "Viewing group B" })).toBeVisible();
  for (const [prefix, dims] of [["", pick], ["b-", other]] as const) {
    for (const [i, value] of dims.entries()) await expect(page.getByTestId(`${prefix}dim-${i}`)).toHaveValue(value);
    const cell = cells[dims.join("|")];
    await expect(page.getByTestId(prefix + "cell-n")).toHaveText(String(cell.n));
    await expect(page.getByTestId(prefix + "cell-success")).toHaveText(String(cell.success));
    await expect(page.getByTestId(prefix + "interval")).toHaveText(`${pct(cell.low)} to ${pct(cell.high)}`);
  }
  await expect(page.getByTestId("episode").first()).toContainText("__proxy__");
  await expect(page.getByTestId("dataset-link")).toHaveAttribute("href", site.project.dataset);
  for (const width of [320, 375, 1024, 1366]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
  await page.getByRole("button", { name: "Reset all" }).click();
  await expect(page.getByTestId("b-cell")).toHaveCount(0);
  await expect(page.getByTestId("cell-n")).toHaveText(String(site.replication.scored));
  await expect(page).toHaveURL(/\/explore\/$/);
});

test("invalid URL filters are discarded and manual copying works without clipboard permission", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await page.goto("explore/?framework=unknown&repeated=maybe&page=-1&group=b");
  await expect(page).toHaveURL(/\/explore\/$/);
  await page.getByRole("button", { name: "Copy share link" }).click();
  await expect(page.getByRole("textbox", { name: "Share link" })).toHaveValue(page.url());
});
