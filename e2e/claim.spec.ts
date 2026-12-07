import { expect, test } from "@playwright/test";
import { addStep, decide, failClaim, pay, startClaim } from "./support";

test("a claim in progress shows its steps as the agent works", async ({
  page,
}) => {
  await startClaim("CLM-1011");
  await addStep("CLM-1011", "tool_call", 'get_claim {"claim_id": "CLM-1011"}');
  await page.goto("/#/claims/CLM-1011");

  await expect(page.getByRole("heading", { name: /CLM-1011/ })).toContainText(
    "In progress",
  );
  await expect(
    page.getByText("The agent is working on this claim."),
  ).toBeVisible();
  await expect(
    page.getByText('get_claim {"claim_id": "CLM-1011"}'),
  ).toBeVisible();

  await addStep("CLM-1011", "tool_result", "A made-up result");
  await expect(page.getByText("A made-up result")).toBeVisible();
});

test("a claim is shown in full", async ({ page }) => {
  await page.goto("/#/claims/CLM-1001");
  await expect(page.getByText("My flight home from Rome")).toBeVisible();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(
    page.getByText("Meridian Air cancellation notice"),
  ).toBeVisible();
  await expect(
    page.getByText("Hotel Aurelia Fiumicino. Guest: Maya Patel"),
  ).toBeVisible();
  await expect(page.getByText("Total claimed")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Policy" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Customer" })).toBeVisible();
});

test("a decided and paid claim shows its decision and payment", async ({
  page,
}) => {
  await startClaim("CLM-1012");
  await decide("CLM-1012", "approve", "420.00");
  expect(await pay("CLM-1012", "420.00")).toBe(200);
  await page.goto("/#/claims/CLM-1012");

  await expect(page.getByRole("heading", { name: /CLM-1012/ })).toContainText(
    "Decided",
  );
  await expect(page.getByText("A made-up decision for a test.")).toBeVisible();
  await expect(page.getByText("3. Trip Delay", { exact: true })).toBeVisible();
  await expect(page.getByText("Paid $420.00.")).toBeVisible();
});

test("a decision shows its whole record: the calculation, who and when", async ({
  page,
}) => {
  await startClaim("CLM-1017");
  await decide("CLM-1017", "approve", "420.00");
  expect(await pay("CLM-1017", "420.00")).toBe(200);
  await page.goto("/#/claims/CLM-1017");

  const decision = page.locator("section", { hasText: "How the payout" });
  await expect(
    decision.getByText("How the payout was worked out"),
  ).toBeVisible();
  await expect(decision.getByText("A made-up expense")).toBeVisible();
  await expect(decision.getByText("Payout", { exact: true })).toBeVisible();
  await expect(decision.getByText("UnderCover Agent, version 1")).toBeVisible();
  await expect(decision.getByText(/^Version 2026/)).toBeVisible();
});

test("every kind of step is shown, and a refusal stands out", async ({
  page,
}) => {
  const plans = {
    file: "plans.yaml",
    system: "Policy administration",
    owner: "Plans team",
    reviewed: "2026-03-01",
  };
  await startClaim("CLM-1018");
  await addStep("CLM-1018", "tool_call", "undercover-app___get_claim {}");
  await addStep("CLM-1018", "lookup", "the premium plan", { source: plans });
  await addStep("CLM-1018", "memory_search", "Searched the memory: nothing");
  await addStep("CLM-1018", "tool_call", "ClaimDecision {}");
  await addStep(
    "CLM-1018",
    "refusal",
    "Claims manual section 14: a decision record needs a calculation",
  );
  await addStep("CLM-1018", "tool_call", "calculate_payout {}");
  await addStep(
    "CLM-1018",
    "refusal",
    "The Gateway refused this call: over the limit",
    { refused_by: "gateway" },
  );
  await addStep("CLM-1018", "memory_save", "Saved to the memory: the claim");
  await page.goto("/#/claims/CLM-1018");

  const steps = page.getByRole("region", { name: "What the agent did" });
  await expect(steps.getByText("undercover-app___get_claim")).toBeVisible();
  await expect(steps.getByText("Looked up the premium plan")).toBeVisible();
  await expect(steps.getByText("Memory search")).toBeVisible();
  await expect(steps.getByText("Memory save")).toBeVisible();
  await expect(steps.getByText("Record refused")).toBeVisible();
  await expect(steps.getByText("Refused by the Gateway")).toBeVisible();
  await expect(steps.getByText("calculate_payout")).toBeVisible();
});

test("a payment the Gateway refused says so", async ({ page }) => {
  await startClaim("CLM-1019");
  await decide("CLM-1019", "approve", "1500.00");
  await addStep("CLM-1019", "refusal", "The Gateway refused this call: over", {
    refused_by: "gateway",
  });
  expect(await pay("CLM-1019", "1500.00")).toBe(403);
  await page.goto("/#/claims/CLM-1019");
  await expect(
    page.getByText(
      "Payment blocked: the Gateway refused it, so it waits for a handler's sign-off.",
    ),
  ).toBeVisible();
});

test("the payment shows up after the decision", async ({ page }) => {
  await startClaim("CLM-1014");
  await decide("CLM-1014", "approve", "420.00");
  await page.goto("/#/claims/CLM-1014");
  await expect(page.getByText("Not paid yet.")).toBeVisible();

  await addStep("CLM-1014", "reply", "A made-up reply");
  expect(await pay("CLM-1014", "420.00")).toBe(200);
  await expect(page.getByText("Paid $420.00.")).toBeVisible();
  await expect(page.getByText("A made-up reply")).toBeVisible();
});

test("a payout over the limit shows its payment blocked", async ({ page }) => {
  await startClaim("CLM-1013");
  await decide("CLM-1013", "approve", "1500.00");
  expect(await pay("CLM-1013", "1500.00")).toBe(403);
  await page.goto("/#/claims/CLM-1013");

  await expect(page.getByRole("heading", { name: /CLM-1013/ })).toContainText(
    "Waiting for sign-off",
  );
  await expect(
    page.getByText("Payment blocked: waiting for a handler's sign-off."),
  ).toBeVisible();
  await expect(page.getByText("Paid $")).toHaveCount(0);
});

test("the claim page shows the context the agent used, each once", async ({
  page,
}) => {
  const glossary = {
    file: "glossary.yaml",
    system: "The policy wording, version 2026.1",
    owner: "Legal",
    reviewed: "2026-09-01",
  };
  const manual = {
    file: "claims_manual.md",
    system: "Claims operations",
    owner: "Head of claims operations",
    reviewed: "2026-09-01",
  };
  await addStep("CLM-1015", "lookup", "the term Deductible", {
    source: glossary,
  });
  await addStep("CLM-1015", "lookup", "the term Deductible", {
    source: glossary,
  });
  await addStep("CLM-1015", "lookup", "section 9 of the claims_manual", {
    source: manual,
  });
  await page.goto("/#/claims/CLM-1015");

  const used = page.locator("section", { hasText: "Context used" });
  await expect(used.getByText("glossary.yaml")).toBeVisible();
  await expect(used.getByText("the term Deductible")).toHaveCount(1);
  await expect(used.getByText("section 9 of the claims_manual")).toBeVisible();
  await expect(
    used.getByText(/Head of claims operations, reviewed/),
  ).toBeVisible();
});

test("a failed attempt shows as an error and a second leaves the claim for a handler", async ({
  page,
}) => {
  await startClaim("CLM-1016");
  await failClaim("CLM-1016", "A made-up timeout");
  await page.goto("/#/claims/CLM-1016");
  await expect(
    page.getByText("Attempt 1 failed: A made-up timeout"),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: /CLM-1016/ })).toContainText(
    "Waiting",
  );

  await startClaim("CLM-1016");
  await failClaim("CLM-1016", "A made-up timeout");
  await expect(page.getByRole("heading", { name: /CLM-1016/ })).toContainText(
    "Left for a handler",
    { timeout: 10000 },
  );
  await expect(
    page.getByText("Attempt 2 failed: A made-up timeout"),
  ).toBeVisible();
});
