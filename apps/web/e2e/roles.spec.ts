import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("every staff page renders for the Mayor without errors, with demo labelling", async ({ browser }) => {
  const page = await loginAs(browser, "mayor");
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const [path, heading] of [
    ["/app", /mayor/i], ["/app/complaints", /complaints/i], ["/app/map", /city map/i], ["/app/assistant", /assistant/i],
    ["/app/sanitation", /sanitation/i], ["/app/infrastructure", /infrastructure/i], ["/app/projects", /projects/i], ["/app/integrations", /integration hub/i], ["/app/reports", /performance report/i],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expect(page.getByText("DEMO DATA").first()).toBeVisible();
  }
  await page.goto("/app/admin");
  await expect(page).toHaveURL(/\/app\/?$/); // Mayor has no admin access
  expect(errors).toEqual([]);
});

test("integration hub never claims a live government connection", async ({ browser }) => {
  const page = await loginAs(browser, "commissioner");
  await page.goto("/app/integrations");
  await expect(page.getByText(/no live government integration is active/i)).toBeVisible();
  await expect(page.getByText(/live — verified/i)).toHaveCount(0);
});

test("AI assistant answers from approved reports with provenance", async ({ browser }) => {
  const page = await loginAs(browser, "mayor");
  await page.goto("/app/assistant");
  await page.getByRole("button", { name: "Which ward has the most unresolved complaints?" }).click();
  await expect(page.getByText(/^Ward \d+ \(.+\) has the most unresolved/)).toBeVisible();
  await expect(page.getByText("ward_ranking").first()).toBeVisible();
  await expect(page.getByText(/includes demo data/i)).toBeVisible();
});

test("citizen cannot open staff workspace", async ({ browser }) => {
  const page = await loginAs(browser, "citizen");
  await page.goto("/app/complaints");
  await expect(page).toHaveURL(/\/citizen/);
});

test("each role lands on its own dashboard", async ({ browser }) => {
  for (const [role, heading] of [
    ["mayor", /mayor/i],
    ["commissioner", /operations command centre/i],
    ["head", /streetlights/i],
    ["field", /good (morning|afternoon|evening)/i],
    ["auditor", /audit & compliance overview/i],
    ["admin", /platform administration/i],
  ] as const) {
    const page = await loginAs(browser, role);
    await expect(page).toHaveURL(/\/app\/?$/);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await page.context().close();
  }
});

test("sign-in pages are per role: wrong page is refused, citizen can use a demo OTP", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("link", { name: /mayor’s office/i })).toBeVisible();
  // A citizen account on the Mayor's page is refused and pointed to the right page.
  await page.goto("/login/mayor");
  await page.fill("#email", "citizen@demo.bathinda360.example");
  await page.fill("#password", "Citizen@2026!");
  await page.click("button[type=submit]");
  await expect(page.getByRole("alert")).toContainText(/citizen sign-in/i);
  // Citizen signs in with a mobile OTP; demo mode shows the code and says no SMS was sent.
  await page.goto("/login/citizen");
  await page.fill("#phone", "9000000001");
  await page.getByRole("button", { name: /send one-time code/i }).click();
  await expect(page.getByText(/no sms was sent/i)).toBeVisible();
  const code = (await page.getByTestId("demo-otp").innerText()).trim();
  await page.fill("#otp", code);
  await page.getByRole("button", { name: /verify and sign in/i }).click();
  await expect(page).toHaveURL(/\/citizen/);
});
