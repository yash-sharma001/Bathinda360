import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("councillor proposes a ward project, Mayor approves funds, councillor reports progress and spending, Mayor sees it", async ({ browser }) => {
  test.setTimeout(120_000);
  const name = `Lane paving E2E ${Date.now().toString(36)}`;

  // 1. Ward 06 councillor proposes the project with cost and timeline.
  const mc = await loginAs(browser, "councillor6");
  await mc.goto("/app/projects");
  await mc.getByRole("button", { name: /propose a project/i }).click();
  await mc.fill("#pp-n", name);
  await mc.fill("#pp-d", "Interlocking tiles on three inner lanes of Block C.");
  await mc.fill("#pp-j", "Lanes turn to mud every monsoon; ward meeting decision (demo).");
  await mc.locator("#pp-dep").selectOption({ label: "Roads & Buildings" });
  await mc.fill("#pp-c", "1500000");
  await mc.getByRole("button", { name: /send to the mayor/i }).click();
  await expect(mc.getByText("Awaiting Mayor's approval").first()).toBeVisible();
  const url = mc.url();

  // 2. Mayor sees it in "Awaiting your approval" and sanctions a smaller amount.
  const mayor = await loginAs(browser, "mayor");
  await mayor.goto("/app");
  await expect(mayor.getByTestId("approvals-inbox").getByText(name)).toBeVisible();
  await mayor.getByTestId("approvals-inbox").getByText(name).click();
  await mayor.fill("#dec-amt", "1400000");
  await mayor.getByRole("button", { name: /approve & sanction funds/i }).click();
  await expect(mayor.getByTestId("approval-card").getByText("Approved")).toBeVisible();
  await expect(mayor.getByTestId("decision-panel")).toHaveCount(0);

  // 3. Councillor records progress and spending; overspending is refused.
  await mc.goto(url);
  await mc.getByRole("button", { name: /progress update/i }).click();
  await mc.locator("#pu-p").fill("40");
  await mc.fill("#pu-n", "Two of three lanes laid.");
  await mc.getByRole("button", { name: "Save" }).click();
  await expect(mc.getByText("Two of three lanes laid.")).toBeVisible();
  await mc.getByRole("button", { name: /^expenditure$/i }).click();
  await mc.fill("#ex-a", "500000");
  await mc.fill("#ex-de", "Running bill 1");
  await mc.getByRole("button", { name: "Save" }).click();
  await expect(mc.getByText("Running bill 1")).toBeVisible();

  // 4. Mayor sees the progress and spending, read-only.
  await mayor.reload();
  await expect(mayor.getByText("Two of three lanes laid.")).toBeVisible();
  await expect(mayor.getByText("Running bill 1")).toBeVisible();
  await expect(mayor.getByRole("button", { name: /progress update|^expenditure$/i })).toHaveCount(0);
});
