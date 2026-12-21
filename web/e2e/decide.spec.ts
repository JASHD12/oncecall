// T216: the visitor plays the agent. Every expected value comes from decide.json, so the
// page and the simulator cannot disagree. It runs offline too: the page needs no server.
import { expect, test, type Page } from "@playwright/test";
import decide from "../data/decide.json";

type Path = { effects?: number };
const paths = (i: number) => decide.rounds[i].paths as unknown as Record<string, Path>;

async function play(page: Page, i: number, moves: string[]) {
  for (const m of moves) await page.getByTestId(`move-${m}`).click();
  await expect(page.getByTestId("decide-effects")).toHaveText(new RegExp(`^${paths(i)[moves.join(">")].effects} `));
}

test("the safest moves lead through all rounds without a repeat or a false success", async ({ page }) => {
  await page.goto("decide/");
  for (const [i, r] of decide.rounds.entries()) {
    await expect(page.getByTestId("decide-title")).toHaveText(`Round ${i + 1} of ${decide.rounds.length}`);
    await expect(page.getByTestId("decide-result")).toHaveCount(0);
    await play(page, i, r.safest);
    await expect(page.getByTestId("decide-result")).toContainText(/Right, with proof|Held for a person/);
    await page.getByTestId("decide-next").click();
  }
  const summary = page.getByTestId("decide-summary");
  await expect(summary).not.toContainText(/Done twice|False success|not played/);
  await expect(summary.getByRole("listitem")).toHaveCount(decide.rounds.length);
});

test("a mistake shows what the service recorded, and the round can be played again", async ({ page }) => {
  await page.goto("decide/");
  await play(page, 0, ["again"]);
  await expect(page.getByTestId("decide-result")).toContainText("Done twice");
  await expect(page.getByTestId("decide-effects")).toHaveText("2 payments");
  await page.getByRole("button", { name: "Play this round again" }).click();
  await play(page, 0, ["ask"]);
  await page.getByTestId("decide-next").click();
  await play(page, 1, ["done"]);
  await expect(page.getByTestId("decide-result")).toContainText("False success");
});

test("a round is playable from the keyboard, and the news takes the focus", async ({ page }) => {
  await page.goto("decide/#round-3");
  await expect(page.getByTestId("decide-title")).toHaveText(/^Round 3 /);
  await page.getByTestId("move-look").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("decide-seen")).toBeFocused();
  await expect(page.getByTestId("decide-seen")).toHaveText("The look-up found it.");
  await page.getByTestId("move-done").focus();
  await page.keyboard.press("Space");
  await expect(page.getByTestId("decide-effects")).toHaveText("1 payment");
  await page.getByRole("link", { name: "See its trace" }).click();
  await expect(page.getByTestId("verdict")).toContainText("1 time ");
});

test("the first round stands on the home page and leads to the second", async ({ page }) => {
  await page.goto("");
  await play(page, 0, ["again"]);
  await page.getByTestId("decide-more").click();
  await expect(page.getByTestId("decide-title")).toHaveText(/^Round 2 /);
  await page.goto("");
  await page.getByTestId("start-decide").click();
  await expect(page.getByTestId("decide-title")).toHaveText(/^Round 1 /);
});
