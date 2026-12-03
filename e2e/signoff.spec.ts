import { expect, test } from "@playwright/test";
import {
  decide,
  pay,
  signInOnThePage,
  signOff,
  startClaim,
  toldToTheAgent,
} from "./support";

test("a handler signs off a held payout, which pays it, and the agent is told", async ({
  page,
}) => {
  await startClaim("CLM-1020");
  await decide("CLM-1020", "approve", "1500.00");
  await page.goto("/#/claims/CLM-1020");
  await expect(
    page.getByText("Payment blocked: waiting for a handler's sign-off."),
  ).toBeVisible();

  await page.getByRole("button", { name: "Sign off" }).click();

  await expect(page.getByRole("heading", { name: /CLM-1020/ })).toContainText(
    "Decided",
  );
  await expect(page.getByText("Paid $1,500.00.")).toBeVisible();
  await expect(page.getByText(/Signed off by Dana Whitfield on/)).toBeVisible();
  await expect.poll(toldToTheAgent).toContain("CLM-1020");
});

test("a payment over the limit is refused even after a sign-off", async () => {
  await startClaim("CLM-1023");
  await decide("CLM-1023", "approve", "1500.00");
  expect(await pay("CLM-1023", "1500.00")).toBe(403);
  expect(await signOff("CLM-1023")).toBe(200);
  expect(await pay("CLM-1023", "1500.00")).toBe(403);
});

test("a second sign-off does not tell the agent again", async () => {
  await startClaim("CLM-1021");
  await decide("CLM-1021", "approve", "1200.00");
  expect(await signOff("CLM-1021")).toBe(200);
  expect(await signOff("CLM-1021")).toBe(200);
  await expect
    .poll(async () =>
      (await toldToTheAgent()).filter((id) => id === "CLM-1021"),
    )
    .toHaveLength(1);
});

test.describe("a handler who may not sign off", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("is told why, and is refused", async ({ page }) => {
    await startClaim("CLM-1022");
    await decide("CLM-1022", "approve", "1300.00");
    await page.goto("/#/claims/CLM-1022");
    await signInOnThePage(page, "marcus.oyelaran");

    await expect(
      page.getByText(/You can't sign off this payout/),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign off" })).toBeHidden();
    expect(await signOff("CLM-1022", "marcus.oyelaran")).toBe(403);
  });
});
