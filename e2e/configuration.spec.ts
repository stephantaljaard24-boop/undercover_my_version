import { expect, test } from "@playwright/test";

test("the configuration page shows version 1", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Configuration" }).click();
  await expect(page).toHaveURL(/#\/configuration$/);
  const current = page.getByRole("region", { name: "Current version" });
  await expect(current).toContainText("Version 1");
  await expect(current).toContainText("openai/gpt-6-luna");
  await expect(current).toContainText("Accuse a customer of dishonesty");
  await expect(
    page.getByRole("heading", {
      name: "Version 1 is the first, so it changed nothing",
    }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("table", { name: "Versions" })
      .getByRole("row", { name: /Version 1/ }),
  ).toContainText("Current");
});
