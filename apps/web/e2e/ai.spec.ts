import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("a resident asks the help assistant and gets an answer with sources", async ({ page }) => {
  await page.goto("/info?tab=ask");
  const chat = page.getByTestId("help-chat");
  await chat.getByLabel("Your question").fill("How do I pay property tax?");
  await chat.getByRole("button", { name: "Ask" }).click();
  const answer = page.getByTestId("help-answer").last();
  await expect(answer).toBeVisible({ timeout: 30_000 });
  await expect(answer.getByTestId("ai-sources")).toContainText("Official Bathinda services and where to go");
  await answer.getByRole("button", { name: "Helpful", exact: true }).click();
  await expect(answer).toContainText("Thanks for the feedback");
});

test("commissioner adds a document: draft is not searchable until approved", async ({ browser }) => {
  const page = await loginAs(browser, "commissioner");
  await page.goto("/app/knowledge");
  const title = `E2E community hall rules ${Date.now()}`;
  const marker = `zyxhall${Date.now()}`;
  await page.getByRole("button", { name: "Add document" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Published by").fill("E2E test office");
  await page.getByLabel("…or paste the text").fill(`Residents can book the ${marker} community hall by applying seven days in advance at the zonal office.`);
  await page.getByRole("button", { name: "Add as draft" }).click();
  const row = page.getByTestId("kb-row").filter({ hasText: title });
  await expect(row).toContainText("draft");

  const search = async () => {
    await page.getByRole("tab", { name: /Test search/ }).click();
    await page.getByLabel("Search query").fill(marker);
    await page.getByRole("button", { name: "Search", exact: true }).click();
  };
  await search();
  await expect(page.getByText("No approved passage matches")).toBeVisible();

  await page.getByRole("tab", { name: /Documents/ }).click();
  await row.getByRole("button", { name: "Approve" }).click();
  await expect(row).toContainText("approved");
  await search();
  await expect(page.getByText(title).first()).toBeVisible();

  await page.getByRole("tab", { name: /Documents/ }).click();
  await row.getByRole("button", { name: `Archive ${title}` }).click();
  await expect(row).toContainText("archived");
});
