import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("complaint is registered to the pinned ward and reaches that ward's councillor", async ({ browser }) => {
  // Citizen: the ward defaults to their registered ward, then follows the map pin.
  const citizen = await loginAs(browser, "citizen", { geolocation: true });
  await citizen.goto("/citizen/report");
  await citizen.fill("#title", "Open drain cover near the market");
  await citizen.fill("#description", "The drain cover near the vegetable market is broken and open, it is dangerous at night.");
  await citizen.getByRole("button", { name: "Next" }).click();
  await expect(citizen.locator("#ward")).toHaveValue(/.+/);
  await expect(citizen.getByText("Your registered ward")).toBeVisible();
  await citizen.getByRole("button", { name: /use my current location/i }).click();
  await expect(citizen.getByText("Detected from your pin")).toBeVisible();
  await expect(citizen.locator("#ward option:checked")).toHaveText(/^25\. /);
  await citizen.getByRole("button", { name: "Next" }).click();
  await expect(citizen.locator("dd", { hasText: "25. Sample Ward 25" })).toBeVisible();
  await citizen.getByRole("button", { name: /submit complaint/i }).click();
  await expect(citizen.getByRole("heading", { name: /complaint submitted/i })).toBeVisible();
  const reference = (await citizen.locator(".font-mono").first().innerText()).trim();

  // Ward 25's councillor lands on their ward dashboard and finds the complaint.
  const councillor = await loginAs(browser, "councillor25");
  await expect(councillor).toHaveURL(/\/app\/wards\/[0-9a-f-]+$/);
  await expect(councillor.getByRole("heading", { level: 1, name: "Sample Ward 25" })).toBeVisible();
  await expect(councillor.getByText(/^my ward/i).first()).toBeVisible();
  // Everything about the ward, not only complaints: sanitation, infrastructure and works tabs, limited to this ward.
  await councillor.getByRole("tab", { name: "Sanitation" }).click();
  await expect(councillor.getByText("Ward collection schedule")).toBeVisible();
  await councillor.getByRole("tab", { name: "Development works" }).click();
  await expect(councillor.getByText(/fictional development works/i)).toBeVisible();
  await councillor.getByRole("tab", { name: "Complaints overview" }).click();
  await councillor.getByRole("button", { name: /ward complaints/i }).click();
  await councillor.getByPlaceholder(/search reference/i).fill(reference);
  await councillor.getByPlaceholder(/search reference/i).press("Enter");
  await councillor.getByRole("link", { name: reference }).click();
  await expect(councillor.getByText(/contact details are hidden/i)).toBeVisible();
  await expect(councillor.getByRole("button", { name: /^assign$/i })).toHaveCount(0);
  await councillor.getByPlaceholder(/add an internal remark/i).fill("Residents report two children nearly fell in; please prioritise.");
  await councillor.getByRole("button", { name: "Post" }).click();
  await expect(councillor.getByText(/nearly fell in/)).toBeVisible();

  // Another ward's councillor cannot open it.
  const other = await loginAs(browser, "councillor6");
  await other.goto(councillor.url());
  await expect(other.getByText(/not found/i).first()).toBeVisible();
});

test("Mayor sees the ward performance matrix and drills into a ward", async ({ browser }) => {
  const mayor = await loginAs(browser, "mayor");
  await mayor.goto("/app/wards");
  await expect(mayor.getByRole("heading", { name: "Ward performance matrix" })).toBeVisible();
  const rows = mayor.locator("tbody tr");
  await expect(rows).toHaveCount(51); // city total + 50 wards
  await mayor.getByLabel("Search wards").fill("25");
  await expect(rows).toHaveCount(2);
  await mayor.getByRole("link", { name: /^25\. Sample Ward 25$/ }).click();
  await expect(mayor.getByRole("heading", { name: "Sample Ward 25" })).toBeVisible();
  await expect(mayor.getByText(/Ward Councillor:/)).toBeVisible();
  await expect(mayor.getByText(/Rank \d+ of 50/).first()).toBeVisible();
});
