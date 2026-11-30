import { expect, test } from "@playwright/test";

test("a handler changes a setting through the confirmation", async ({
  page,
}) => {
  await page.goto("/#/settings");
  const limit = page.getByLabel("Spending limit for each round");
  await expect(limit).toHaveValue("0.50");
  await limit.fill("0.75");
  await page.getByRole("button", { name: "Save settings" }).click();
  const dialog = page.getByRole("dialog", { name: "Save these settings?" });
  await expect(dialog).toContainText(
    "Spending limit for each round: $0.50 to $0.75",
  );
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog).toBeHidden();

  await page.reload();
  await expect(limit).toHaveValue("0.75");
  const changes = page.getByRole("table", { name: "Changes to the settings" });
  await expect(changes.getByRole("row").nth(1)).toContainText("Dana Whitfield");
});

test("the appearance is switched and remembered", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/#/settings");
  const background = () =>
    page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const light = "rgb(240, 244, 245)";
  const dark = "rgb(4, 35, 46)";
  await expect.poll(background).toBe(light);

  await page.getByRole("radio", { name: "Dark" }).check();
  await expect.poll(background).toBe(dark);
  await page.reload();
  await expect(page.getByRole("radio", { name: "Dark" })).toBeChecked();
  await expect.poll(background).toBe(dark);

  await page.getByRole("radio", { name: "Light" }).check();
  await expect.poll(background).toBe(light);
  await page.getByRole("radio", { name: "Same as the computer" }).check();
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(background).toBe(dark);
});
