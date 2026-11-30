import { expect, test } from "@playwright/test";
import {
  latestRound,
  recordInRound,
  runRoundEvaluations,
  signInOnThePage,
} from "./support";

test("Dana starts a round and approves a change the improver proposes", async ({
  page,
  browser,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Improvement" }).click();
  const round = page.getByRole("region", { name: "Round" });
  await round.getByRole("button", { name: "Start a round" }).click();
  const current = round.locator('[aria-current="step"]');
  await expect(current).toContainText("First evaluations");

  // The test plays the agent's service from here, with made-up answers.
  const { round_id: roundId } = await latestRound();
  await runRoundEvaluations(roundId, "first", "refer");
  await recordInRound(roundId, "stage", { stage: "improving" });
  await recordInRound(roundId, "proposals/change", {
    instructions: "Check the exclusions before you approve.",
    model: "openai/gpt-6-luna",
    effort: "medium",
    reason: "Approvals went where declines belong.",
  });

  const proposal = page.getByRole("region", { name: "Waiting for approval" });
  await expect(proposal).toContainText("Approvals went where declines belong.");
  await expect(proposal).toContainText(
    "Check the exclusions before you approve.",
  );
  await expect(current).toContainText("Change waiting for approval");
  await proposal.getByRole("button", { name: "Approve" }).click();
  const dialog = page.getByRole("dialog", { name: "Approve this change?" });
  await dialog.getByRole("button", { name: "Approve" }).click();
  await expect(current).toContainText("Evaluations");

  await recordInRound(roundId, "version");
  await runRoundEvaluations(roundId, "version", "refer");
  await recordInRound(roundId, "verdict");

  const verdict = round.getByRole("region", { name: "Verdict" });
  await expect(verdict).toContainText("Rolled back");
  await expect(verdict).toContainText("It missed the objectives");
  const rounds = page.getByRole("table", { name: "Rounds" });
  await expect(rounds).toContainText(
    "Dana Whitfield approved a change (saved as version 2)",
  );
  // 150 claims at $0.0001, with their grades.
  await expect(round).toContainText(/Cost so far\$0\.01\d{4} of \$/);
  await expect(
    page.getByRole("img", { name: /Version 2: .*rolled back/ }),
  ).toHaveCount(2);

  const other = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  });
  const marcus = await other.newPage();
  await marcus.goto("/#/improvement");
  await signInOnThePage(marcus, "marcus.oyelaran");
  await expect(marcus.getByText(/You can't stop this round/)).toBeVisible();
  await expect(marcus.getByRole("table", { name: "Rounds" })).toContainText(
    "Dana Whitfield approved a change",
  );
  await other.close();
  await recordInRound(roundId, "finish", { reason: "The test is done." });
});
