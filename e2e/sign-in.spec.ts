import { expect, test } from "@playwright/test";
import { signInOnThePage } from "./support";

// These start signed out.
test.use({ storageState: { cookies: [], origins: [] } });

for (const address of [
  "/",
  "/#/claims/CLM-1001",
  "/#/scoreboard",
  "/#/evaluations/evaluation-none",
  "/#/configuration",
  "/#/settings",
]) {
  test(`${address} shows the sign-in page until a handler signs in`, async ({
    page,
  }) => {
    await page.goto(address);
    await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("navigation")).toBeHidden();
  });
}

test("a handler signs in, sees their name and signs out", async ({ page }) => {
  await page.goto("/#/scoreboard");
  await signInOnThePage(page, "marcus.oyelaran", "not-the-password");
  await expect(page.getByRole("alert")).toHaveText(
    "The email or password is wrong.",
  );

  await signInOnThePage(page, "marcus.oyelaran");
  await expect(page.getByText("Marcus Oyelaran")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Scoreboard" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Scoreboard" })).toHaveAttribute(
    "aria-current",
    "page",
  );

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
});
