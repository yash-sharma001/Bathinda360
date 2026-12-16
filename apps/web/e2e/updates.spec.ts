import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("councillor publishes a ward update; the ward's citizen gets it and it is public in the Info Center", async ({ browser }) => {
  const title = `Mosquito fogging tonight ${Date.now()}`;

  const councillor = await loginAs(browser, "councillor6");
  await councillor.getByRole("link", { name: "City updates" }).click();
  await expect(councillor.getByRole("heading", { level: 1, name: "City updates" })).toBeVisible();
  await expect(councillor.locator("#ward_id")).toHaveValue(/Ward 06/); // fixed to own ward
  await councillor.fill("#title", title);
  await councillor.fill("#body", "Fogging will be done in all lanes from 19:00. Keep windows open briefly.");
  await councillor.selectOption("#category", "HEALTH");
  await councillor.getByRole("button", { name: /review and publish/i }).click();
  await councillor.getByRole("button", { name: /publish now/i }).click();
  await expect(councillor.getByText(/resident.* notified in the app/)).toBeVisible();

  const citizen = await loginAs(browser, "citizen"); // demo citizen lives in Ward 06
  await citizen.goto("/citizen/notifications?kind=updates");
  await expect(citizen.getByTestId("notification-list").getByText(title)).toBeVisible();
  await citizen.getByTestId("notification-list").getByText(title).click();
  await expect(citizen).toHaveURL(/\/info\/updates\//);
  await expect(citizen.getByRole("main").getByText(title)).toBeVisible();
  await expect(citizen.getByRole("main").getByText("Councillor, Ward 06").first()).toBeVisible();

  const anon = await (await browser.newContext()).newPage();
  await anon.goto("/info");
  await expect(anon.getByTestId("update-feed").getByText(title)).toBeVisible();
  await anon.getByRole("tab", { name: "Helplines" }).click();
  await expect(anon.getByRole("link", { name: /Emergency \(all services\).*112/ })).toBeVisible();
});

test("roles without publishing rights do not get the publish screen", async ({ browser }) => {
  const auditor = await loginAs(browser, "auditor");
  await expect(auditor.getByRole("link", { name: "City updates" })).toHaveCount(0);
  await auditor.goto("/app/announcements");
  await expect(auditor).toHaveURL(/\/app\/?$/);
  await expect(auditor.getByRole("link", { name: "Notifications" })).toBeVisible();
});
