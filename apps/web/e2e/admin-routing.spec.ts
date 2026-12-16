import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("commissioner creates a department and a category; citizens can pick it straight away", async ({ browser }) => {
  const tag = Date.now().toString(36).toUpperCase();
  const dept = `Animal Control ${tag}`;
  const cat = `Stray cattle ${tag}`;
  const com = await loginAs(browser, "commissioner");
  await com.goto("/app/admin");
  await com.getByRole("tab", { name: "Departments" }).click();
  await com.getByRole("button", { name: /new department/i }).click();
  await com.fill("#dn", dept);
  await com.fill("#dmax", "8");
  await com.getByRole("button", { name: /create department/i }).click();
  await expect(com.getByText(dept).first()).toBeVisible();

  await com.getByRole("tab", { name: "Complaint categories" }).click();
  await com.getByRole("button", { name: /new category/i }).click();
  await com.fill("#cn", cat);
  await com.locator("#cd").selectOption({ label: dept });
  await com.fill("#cs", "24");
  await com.fill("#ck", "stray cattle, cow on road, ਆਵਾਰਾ ਪਸ਼ੂ");
  await com.getByRole("button", { name: /create category/i }).click();
  await expect(com.getByText(cat).first()).toBeVisible();

  const citizen = await loginAs(browser, "citizen");
  await citizen.goto("/citizen/report");
  await expect(citizen.locator("#category option", { hasText: cat })).toHaveCount(1);
});

test("department head sees officer availability and can put an officer on leave", async ({ browser }) => {
  const head = await loginAs(browser, "head");
  await head.goto("/app");
  const board = head.getByTestId("officer-availability");
  await expect(board).toBeVisible();
  const select = board.getByRole("combobox").first();
  await select.selectOption("ON_LEAVE");
  await expect(board.getByText("On leave").first()).toBeVisible();
  await board.getByRole("combobox").first().selectOption("ON_DUTY");
  await expect(board.getByRole("combobox").first()).toHaveValue("ON_DUTY");
});

test("department head adds a field officer who can then sign in, and can deactivate them", async ({ browser }) => {
  const head = await loginAs(browser, "head");
  const board = head.getByTestId("officer-availability");
  await expect(board).toBeVisible();
  await head.getByRole("button", { name: "Add field officer" }).click();
  const email = `fo.e2e${Date.now()}@demo.bathinda360.example`;
  await head.fill("#of-n", "E2E Officer");
  await head.fill("#of-e", email);
  await head.getByRole("button", { name: "Create account" }).click();
  const pw = (await head.getByTestId("temp-password").textContent())!.trim();
  expect(pw).toMatch(/^B360-/);
  await head.getByRole("button", { name: "Done" }).click();
  await expect(board.getByText("E2E Officer")).toBeVisible();

  // The new officer can sign in at the field-officer page with the one-time password.
  const ctx = await browser.newContext();
  const fo = await ctx.newPage();
  await fo.goto("/login/field");
  await fo.fill("input[type=email]", email);
  await fo.fill("input[type=password]", pw);
  await fo.click("button[type=submit]");
  await expect(fo).toHaveURL(/\/app/);
  await ctx.close();

  // Deactivate: the account moves to the deactivated list.
  await head.getByRole("button", { name: "Edit E2E Officer" }).click();
  await head.getByRole("button", { name: "Deactivate account" }).click();
  await expect(board.getByText("Deactivated accounts")).toBeVisible();
});
