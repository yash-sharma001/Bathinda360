import { devices, expect, test } from "@playwright/test";

test.use({ ...devices["Pixel 7"] });

test("phone layout: bottom tab bar, menu, and the app is installable", async ({ page }) => {
  await page.goto("/");
  const tabs = page.getByRole("navigation", { name: "App navigation" });
  await expect(tabs).toBeVisible();
  await tabs.getByRole("link", { name: "Updates" }).click();
  await expect(page).toHaveURL(/\/info/);
  await expect(page.getByTestId("update-feed")).toBeVisible();

  await page.getByRole("button", { name: "Open menu" }).click();
  const menu = page.getByRole("dialog", { name: "Menu" });
  await menu.getByRole("link", { name: "Get the app" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "The Bathinda 360 app" })).toBeVisible();

  const manifest = await page.evaluate(async () => (await fetch("/manifest.webmanifest")).json());
  expect(manifest.display).toBe("standalone");
  expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(expect.arrayContaining(["192x192", "512x512"]));

  // Report goes to citizen sign-in when signed out.
  await tabs.getByRole("link", { name: /report/i }).click();
  await expect(page).toHaveURL(/\/login\/citizen/);
});
