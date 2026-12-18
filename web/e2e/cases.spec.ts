import { expect, test } from "@playwright/test";
import site from "../data/site.json";
import recorded from "../data/recorded.json";

const { cases, replication } = site;
const study = "results/#case-studies";

test("payment case switches real recorded traces without changing the final reply", async ({ page }) => {
  await page.goto(study);
  const panel = page.getByRole("tabpanel", { name: "Payment" });
  const button = panel.getByRole("button", { name: "Use oncecall" });
  for (const mode of ["none", "oncecall"] as const) {
    if (mode === "oncecall") await button.click();
    const run = recorded.runs[`pay_invoice|lost_response|keys|${mode}`];
    await expect(button).toHaveAttribute("aria-pressed", String(mode === "oncecall"));
    await expect(panel.locator("dd")).toHaveText([run.agent_saw.at(-1)!, String(run.effects)]);
    await expect(panel.getByRole("listitem")).toHaveCount(run.ground_truth.length);
    const target = await panel.getByRole("link").getAttribute("href");
    expect(target).toMatch(new RegExp(`/trace/\\?id=${run.id}$`));
  }
  await button.click();
  await panel.getByRole("link").click();
  await expect(page.getByTestId("recorded")).toBeVisible();
  await expect(page.getByTestId("verdict")).toContainText(String(recorded.runs["pay_invoice|lost_response|keys|none"].effects));
});

test("case studies are keyboard navigable and use the recorded denominators", async ({ page }) => {
  await page.goto(study);
  const payment = page.getByRole("tab", { name: "Payment" });
  await payment.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Replication" })).toBeFocused();
  const panel = page.getByRole("tabpanel");
  await expect(panel).toHaveCount(1);
  await expect(panel.locator("dd")).toHaveText([
    `${replication.repeated} of ${replication.scored}`,
    `${replication.repeated_without_protection} of ${replication.without_protection}`,
    `${cases.successes} of ${replication.scored}`,
  ]);
  await expect(panel).toContainText(`${cases.checked} of ${cases.ambiguous}`);
  await expect(panel.getByRole("link", { name: /Replication report/ })).toHaveAttribute("href", `${site.project.repository}/blob/main/docs/REPLICATION.md`);
  await panel.locator("summary").click();
  await expect(panel.getByText(new RegExp(`${cases.payment_misses} of ${cases.payments}`))).toBeVisible();
  await page.getByRole("tab", { name: "Replication" }).press("End");
  await expect(page.getByRole("tab", { name: "Retry matching" })).toBeFocused();
  await expect(panel).toContainText(`${cases.identical} of ${cases.retries} retries`);
  await expect(panel.locator("dd")).toHaveText([
    `${cases.exact_holds} of ${cases.distinct}`, `${cases.false_holds} of ${cases.distinct}`,
  ]);
  await expect(panel.getByRole("link")).toHaveAttribute("href", `${site.project.repository}/blob/main/docs/REPHRASE.md`);
  await page.keyboard.press("Home");
  await expect(payment).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("tab", { name: "Retry matching" })).toHaveAttribute("aria-selected", "true");
});

test("every case fits a small phone and the duplicate email opens the filtered explorer", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 730 });
  await page.goto(study);
  for (const tab of ["Payment", "Retry matching", "Replication"]) {
    await page.getByRole("tab", { name: tab }).click();
    await expect(page.getByRole("tabpanel", { name: tab })).toBeVisible();
    expect(await page.locator("#case-studies").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    expect(await page.getByRole("tabpanel").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await page.getByRole("link", { name: /Find the repeated email/ }).click();
  await expect(page.getByTestId("episode")).toHaveCount(replication.repeated);
  await expect(page.getByTestId("episode").first()).toContainText("__langgraph__");
  await expect(page.getByTestId("episode").first()).toContainText("Passed");
});
