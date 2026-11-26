import { expect, test } from "@playwright/test";
import {
  createDispatch,
  decide,
  failClaim,
  finishRun,
  pay,
  recordUsage,
  setRunClaims,
  startClaim,
  startsReceived,
} from "./support";

test("a dispatch started on the dashboard reaches the agent with N", async ({
  page,
}) => {
  await page.goto("/");
  const agents = page.getByLabel("Claim agents at once");
  await expect(agents).toHaveValue("3");
  await agents.fill("7");
  await page.getByRole("button", { name: "Start dispatch" }).click();
  await expect.poll(startsReceived).toContainEqual({ agents: 7 });
  await expect(page.getByRole("alert")).toBeHidden();
});

test("the run panel follows a dispatch and shows its summary", async ({
  page,
}) => {
  const runId = await createDispatch(3);
  await setRunClaims(runId, ["CLM-1006", "CLM-1007", "CLM-1008", "CLM-1009"]);
  await startClaim("CLM-1006");
  await startClaim("CLM-1007");
  await recordUsage("CLM-1006", runId, "0.00043238", 4200);
  await page.goto("/");

  const run = page.getByRole("region", { name: "Current dispatch" });
  const row = (id: string) => run.getByRole("row", { name: new RegExp(id) });
  const summary = run.getByRole("region", { name: "Summary" });
  await expect(run).toContainText("Running");
  await expect(run).toContainText("Claim agents at once: 3.");
  await expect(row("CLM-1006")).toContainText("In progress");
  await expect(row("CLM-1006")).toContainText("4.2 s");
  await expect(row("CLM-1008")).toContainText("Waiting");
  await expect(summary).toBeHidden();

  await decide("CLM-1006", "approve", "420.00");
  expect(await pay("CLM-1006", "420.00")).toBe(200);
  await decide("CLM-1007", "approve", "1500.00");
  await startClaim("CLM-1008");
  await decide("CLM-1008", "decline", "0.00");
  for (let attempt = 0; attempt < 2; attempt++) {
    await startClaim("CLM-1009");
    await failClaim("CLM-1009", "A made-up failure");
  }
  await recordUsage("CLM-1007", runId, "0.0001", 2000);
  await finishRun(runId);

  await expect(run).toContainText("Finished");
  await expect(summary).toContainText("2 approved, 1 declined, 0 referred.");
  await expect(summary).toContainText("CLM-1007 $1,500.00");
  await expect(summary).toContainText("Left for a handler");
  await expect(row("CLM-1006")).toContainText("Approved $420.00");
  await expect(row("CLM-1006")).toContainText("$0.000432");
  await expect(row("CLM-1007")).toContainText("Waiting for sign-off");
  await expect(row("CLM-1009")).toContainText("Left for a handler");
  await expect(run.getByText("$0.000532")).toBeVisible();
  await expect(run.getByText("Run time")).toBeVisible();
});
