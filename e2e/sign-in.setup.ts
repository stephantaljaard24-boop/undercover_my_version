import { expect, test as setup } from "@playwright/test";
import { DANA_SIGNED_IN } from "./stand-ins";
import { signInOnThePage } from "./support";

setup("Dana Whitfield signs in once, for every spec", async ({ page }) => {
  await page.goto("/");
  await signInOnThePage(page, "dana.whitfield");
  await expect(page.getByText("Senior Claims Handler")).toBeVisible();
  await page.context().storageState({ path: DANA_SIGNED_IN });
});
