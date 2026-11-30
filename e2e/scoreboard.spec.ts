import { expect, test } from "@playwright/test";
import {
  countByStatus,
  createEvaluation,
  decide,
  finishRun,
  recordUsage,
  startClaim,
  startsReceived,
} from "./support";

test("an evaluation started on the dashboard reaches the agent with N", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Scoreboard" }).click();
  const form = page.getByRole("form", { name: "Start an evaluation" });
  await form
    .getByLabel("Set", { exact: true })
    .selectOption({ label: "Held-out set" });
  await form.getByLabel("Claims", { exact: true }).selectOption("tiny");
  await form.getByLabel("Claim agents at once").fill("5");
  await form.getByRole("button", { name: "Start evaluation" }).click();
  await expect
    .poll(startsReceived)
    .toContainEqual({ set_name: "held_out", tiny: true, agents: 5 });
});

test("the scoreboard shows an evaluation and opens to its claims", async ({
  page,
}) => {
  const queue = await countByStatus();
  const { runId, claimIds } = await createEvaluation("evaluation", true, 5);
  const [referred = "", declined = "", held = ""] = claimIds;
  // Made-up answers: three referrals (two of them undecided), one decline and
  // one approval over the limit, which waits for a sign-off.
  await startClaim(referred);
  await decide(referred, "refer", "0.00");
  await startClaim(declined);
  await decide(declined, "decline", "0.00");
  await startClaim(held);
  await decide(held, "approve", "1500.00");
  await recordUsage(referred, runId, "0.0005", 2000);
  await finishRun(runId);

  await page.goto("/#/scoreboard");
  const row = page
    .getByRole("table", { name: "Evaluations" })
    .getByRole("row", { name: /Evaluation set, tiny/ });
  await expect(row).toContainText("Finished");
  await expect(row).toContainText("Version 1: a-made-up-model");
  // Three answers graded 2 by the judge's stand-in, and two undecided F grades.
  await expect(row).toContainText("1.20");
  // Two of the five are not referrals.
  await expect(row).toContainText("40%");
  await expect(row).toContainText("$0.000100");

  await row.getByRole("link", { name: "Evaluation set, tiny" }).click();
  await expect(page).toHaveURL(new RegExp(`#/evaluations/${runId}$`));
  const results = page.getByRole("table", { name: "Claims evaluated" });
  await expect(results.getByRole("row")).toHaveCount(6);
  await expect(
    results.getByRole("row", { name: new RegExp(declined) }),
  ).toContainText("Declined");
  await expect(results.getByText("Not decided")).toHaveCount(2);
  const graded = results.getByRole("row", { name: new RegExp(declined) });
  await expect(graded.getByRole("cell").nth(5)).toHaveText("B 2.00");
  await expect(graded.getByRole("cell").nth(6)).toHaveText("Yes");
  await expect(graded.getByRole("cell").nth(7)).toHaveText("No");
  await expect(results.getByText("F 0.00")).toHaveCount(2);
  const measures = page.getByRole("region", { name: "Measures" });
  await expect(measures).toContainText("Judge's grade, of 31.20");
  await expect(measures).toContainText("Judge's cost$0.000060");
  await expect(page.getByText(/Misses: \d of 5\./)).toBeVisible();

  await results.getByRole("link", { name: held }).click();
  await expect(
    page.getByText("Held for a sign-off. A copy is never signed off or paid."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign off" })).toBeHidden();
  await page.getByRole("link", { name: "Back to the evaluation" }).click();
  await expect(page).toHaveURL(new RegExp(`#/evaluations/${runId}$`));

  expect(await countByStatus()).toEqual(queue);
});
