import { expect, test } from "@playwright/test";
import { fullNameOf, loginAs, makeJpeg } from "./helpers";

/**
 * The automated complaint workflow, end to end:
 * citizen files (picks the suggested category) → routed and assigned automatically → field officer starts,
 * uploads proof and marks it done → department head can only send back, never close → citizen says "not fixed"
 * → same officer reworks with new proof → ward councillor confirms → citizen sees Resolved → Mayor sees it (read-only).
 */
test("complaint lifecycle end to end", async ({ browser }) => {
  test.setTimeout(180_000);
  const unique = `E2E ${Date.now().toString(36)}`;
  const title = `Streetlight not working near gate ${unique}`;

  // 1. Citizen files a complaint and accepts the suggested category.
  const citizen = await loginAs(browser, "citizen", { geolocation: true });
  await citizen.goto("/citizen/report");
  await citizen.fill("#title", title);
  await citizen.fill("#description", "Two street lights near the park gate are not working for three nights. Area is completely dark.");
  await expect(citizen.getByText(/streetlight/i).first()).toBeVisible();
  await citizen.getByRole("button", { name: /use suggestion/i }).click();
  await citizen.getByRole("button", { name: "Next" }).click();
  await citizen.getByRole("button", { name: /use my current location/i }).click();
  await citizen.getByRole("button", { name: "Next" }).click();
  // Regression guard: "Next" must land on the review step, not submit the form.
  await expect(citizen.getByText(/review and submit/i).first()).toBeVisible();
  await expect(citizen.getByRole("heading", { name: /complaint submitted/i })).toHaveCount(0);
  await citizen.getByRole("button", { name: /submit complaint/i }).click();
  await expect(citizen.getByRole("heading", { name: /complaint submitted/i })).toBeVisible();
  const reference = (await citizen.locator(".font-mono").first().innerText()).trim();
  expect(reference).toMatch(/^B360-\d{4}-[A-Z0-9]+$/);
  await citizen.getByRole("button", { name: /track this complaint/i }).click();
  const citizenUrl = citizen.url();
  await expect(citizen.getByTestId("workflow-tracker")).toBeVisible();

  // 2. Department head sees it was routed and assigned automatically (no manual triage needed).
  const head = await loginAs(browser, "head");
  await head.goto(`/app/complaints?view=all&q=${encodeURIComponent(reference)}`);
  await head.getByRole("link", { name: reference }).click();
  await expect(head.getByText("Automatic").first()).toBeVisible();
  await expect(head.getByText(/^Why:/).first()).toBeVisible();
  // For a deterministic test, make sure our demo officer has it (manual override is allowed).
  const officerName = await fullNameOf(head, "field");
  if (!(await head.locator("dd", { hasText: officerName }).count())) {
    const option = head.locator("#asg option", { hasText: officerName });
    await head.locator("#asg").selectOption({ value: (await option.getAttribute("value"))! });
    await head.getByRole("button", { name: /^assign$/i }).click();
    await expect(head.locator("dd", { hasText: officerName })).toBeVisible();
  }

  // 3. Field officer starts work, uploads proof and marks it done.
  const field = await loginAs(browser, "field");
  await field.goto(`/app/complaints?view=all&q=${encodeURIComponent(reference)}`);
  await field.getByRole("link", { name: reference }).click();
  await field.getByRole("button", { name: /start work/i }).click();
  const markDone = field.getByRole("button", { name: /mark work done/i });
  await expect(markDone).toBeDisabled();
  await field.getByTestId("upload-RESOLUTION_EVIDENCE").first().setInputFiles({ name: "fixed.jpg", mimeType: "image/jpeg", buffer: await makeJpeg(field, "repaired") });
  await expect(markDone).toBeEnabled();
  await markDone.click();
  await field.locator("#note-dlg").fill("Replaced two fused LED fittings; lights working.");
  await field.getByRole("button", { name: "Confirm" }).click();
  await expect(field.getByText("Awaiting confirmation").first()).toBeVisible();
  await expect(field.getByRole("button", { name: /ask for confirmation/i })).toBeVisible();

  // 4. The department head cannot close it — only send it back.
  await head.reload();
  await expect(head.getByRole("button", { name: /send back for rework/i })).toBeVisible();
  await expect(head.getByRole("button", { name: /approve/i })).toHaveCount(0);

  // 5. Citizen says it is not fixed → goes back to the same officer.
  await citizen.goto(citizenUrl);
  await expect(citizen.getByTestId("confirm-completion")).toBeVisible();
  await citizen.getByRole("button", { name: /no, not fixed/i }).click();
  await citizen.getByRole("textbox", { name: /what is still wrong/i }).fill("One of the two lights is still off.");
  await citizen.getByRole("button", { name: /^send$/i }).click();
  await expect(citizen.getByText("In progress").first()).toBeVisible();

  // 6. Officer must upload NEW proof after the rework before marking it done again.
  await field.reload();
  await expect(markDone).toBeDisabled();
  await field.getByTestId("upload-RESOLUTION_EVIDENCE").first().setInputFiles({ name: "fixed2.jpg", mimeType: "image/jpeg", buffer: await makeJpeg(field, "both lights on") });
  await expect(markDone).toBeEnabled();
  await markDone.click();
  await field.locator("#note-dlg").fill("Second fitting replaced; both lights now on.");
  await field.getByRole("button", { name: "Confirm" }).click();
  await expect(field.getByText("Awaiting confirmation").first()).toBeVisible();

  // 7. The ward councillor confirms it is done (the complaint is in demo ward 25).
  const councillor = await loginAs(browser, "councillor25");
  await councillor.goto(`/app/complaints?view=all&q=${encodeURIComponent(reference)}`);
  await councillor.getByRole("link", { name: reference }).click();
  await expect(councillor.getByTestId("confirm-completion")).toBeVisible();
  await councillor.getByRole("button", { name: /yes, it's fixed/i }).first().click();
  await councillor.getByTestId("confirm-completion").getByRole("button", { name: /yes, it's fixed/i }).last().click();
  await expect(councillor.getByText("Resolved").first()).toBeVisible();

  // 8. Citizen sees the resolved status and can still give feedback.
  await citizen.goto(citizenUrl);
  await expect(citizen.getByText("Resolved").first()).toBeVisible();
  await expect(citizen.getByText(/rate the service/i)).toBeVisible();

  // 9. The Mayor's Office shows the change in its live updates (read-only).
  const mayor = await loginAs(browser, "mayor");
  await mayor.goto("/app");
  await expect(mayor.getByRole("heading", { level: 1, name: /mayor/i })).toBeVisible();
  await expect(mayor.getByText(/latest updates/i)).toBeVisible();
  await expect(mayor.getByText(reference).first()).toBeVisible();
  await mayor.getByText(reference).first().click();
  await expect(mayor.getByText(/read-only oversight access/i)).toBeVisible();
  await expect(mayor.getByRole("button", { name: /approve|assign|start work|it's fixed/i })).toHaveCount(0);
});
