import { expect, test } from "@playwright/test";
import { countByStatus, decide, failClaim, pay, startClaim } from "./support";

test("each claim shows where it stands, and the counts add up", async ({
  page,
}) => {
  await startClaim("CLM-1001");
  await startClaim("CLM-1002");
  await decide("CLM-1002", "approve", "420.00");
  expect(await pay("CLM-1002", "420.00")).toBe(200);
  await startClaim("CLM-1003");
  await decide("CLM-1003", "approve", "1500.00");
  expect(await pay("CLM-1003", "1500.00")).toBe(403);
  await startClaim("CLM-1004");
  await decide("CLM-1004", "decline", "0.00");
  for (let attempt = 0; attempt < 2; attempt++) {
    await startClaim("CLM-1005");
    await failClaim("CLM-1005", "A made-up failure");
  }

  await page.goto("/");
  const queue = page.getByRole("table", { name: "All claims" });
  await expect(queue.getByRole("row")).toHaveCount(27);
  const row = (id: string) => queue.getByRole("row", { name: new RegExp(id) });
  await expect(row("CLM-1001")).toContainText("In progress");
  await expect(row("CLM-1002")).toContainText("Decided");
  await expect(row("CLM-1002")).toContainText("Approved $420.00");
  await expect(row("CLM-1003")).toContainText("Waiting for sign-off");
  await expect(row("CLM-1003")).toContainText("Approved $1,500.00");
  await expect(row("CLM-1004")).toContainText("Declined");
  await expect(row("CLM-1005")).toContainText("Left for a handler");
  await expect(row("CLM-1025")).toContainText("Waiting");
  await expect(row("CLM-1901")).toContainText("Waiting");

  const counts = await countByStatus();
  const region = page.getByRole("region", { name: "Claims by status" });
  const expected = {
    Waiting: counts.waiting,
    "In progress": counts.in_progress,
    "Waiting for sign-off": counts.awaiting_sign_off,
    Decided: counts.decided,
    "Left for a handler": counts.needs_handler,
  };
  for (const [label, count] of Object.entries(expected)) {
    await expect(
      region.getByText(label, { exact: true }).locator(".."),
    ).toHaveText(`${String(count)}${label}`);
  }
  // Each count is in its status's color: Sea Green, Cerulean and Raspberry here.
  for (const [label, color] of [
    ["Waiting", "rgb(6, 214, 160)"],
    ["Decided", "rgb(17, 138, 178)"],
    ["Left for a handler", "rgb(239, 71, 111)"],
  ] as const) {
    await expect(
      region.getByText(label, { exact: true }).locator(".."),
    ).toHaveCSS("background-color", color);
  }
});

test("a row opens its claim", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1010" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1010$/);
});
