import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("commissioner uses the WhatsApp simulator: citizen reports, officer receives the job card", async ({ browser }) => {
  const page = await loginAs(browser, "commissioner");
  await page.goto("/app/whatsapp");
  await expect(page.getByText("Demo mode — WhatsApp is not connected")).toBeVisible();
  const phone = page.getByTestId("wa-phone");
  const thread = page.getByTestId("wa-thread");
  const say = async (text: string) => {
    await page.getByLabel("Message").fill(text);
    await page.getByRole("button", { name: "Send", exact: true }).click();
    await expect(page.getByLabel("Message")).toHaveValue(""); // cleared once the bot has replied
  };
  await expect(phone).toContainText("Demo Citizen");
  await say("hi");
  await expect(thread).toContainText("Report a problem");
  await say("1");
  await expect(thread).toContainText("What kind of problem");
  const n = (await thread.innerText()).match(/(\d+)\. Streetlight not working/)![1];
  await say(n);
  await say("Street light near the school gate has been off for two nights.");
  await say("6");
  await say("Near the school gate");
  await page.getByRole("button", { name: "Skip photo" }).last().click();
  await expect(thread.getByText(/Complaint registered/).last()).toBeVisible();
  const refs = [...(await thread.innerText()).matchAll(/Complaint registered: (B360-[A-Z0-9-]+)/g)];
  const ref = refs[refs.length - 1][1];

  // The reply says who has the job. If every streetlight officer is at capacity it waits for the department
  // head instead (covered by the backend tests); otherwise the assigned officer gets the job card on WhatsApp.
  const reply = (await thread.innerText()).split(ref)[1];
  const assigned = reply.match(/Assigned to ([^\n.]+\(Demo\))/);
  expect(assigned || /Sent to/.test(reply)).toBeTruthy();
  if (assigned) {
    await page.getByTestId(/wa-contact-/).filter({ hasText: assigned[1] }).first().click();
    await expect(page.getByTestId("wa-thread")).toContainText(ref);
    await expect(page.getByTestId("wa-thread")).toContainText("Demo Citizen");
  }
});

test("people can switch WhatsApp messages on and off in the Notification Center", async ({ browser }) => {
  const page = await loginAs(browser, "field");
  await page.goto("/app/notifications");
  const card = page.getByTestId("whatsapp-card");
  await expect(card).toContainText("Demo: WhatsApp is not connected yet");
  const box = card.getByLabel("WhatsApp messages");
  await expect(box).toBeEnabled();
  const before = await box.isChecked();
  await box.click();
  await expect(box).toBeChecked({ checked: !before });
  await box.click();
  await expect(box).toBeChecked({ checked: before });
});
