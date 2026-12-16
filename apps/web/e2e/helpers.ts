import { expect, type Browser, type Page } from "@playwright/test";

export const DOMAIN = "demo.bathinda360.example";
export const ACCOUNTS = {
  citizen: [`citizen@${DOMAIN}`, "Citizen@2026!"],
  head: [`head.streetlight@${DOMAIN}`, "DeptHead@2026!"],
  field: [`fo.streetlight1@${DOMAIN}`, "Field@2026!"],
  mayor: [`mayor@${DOMAIN}`, "Mayor@2026!"],
  commissioner: [`commissioner@${DOMAIN}`, "Commissioner@2026!"],
  auditor: [`auditor@${DOMAIN}`, "Auditor@2026!"],
  admin: [`admin@${DOMAIN}`, "Admin@2026!"],
  councillor6: [`councillor.w06@${DOMAIN}`, "Councillor@2026!"],
  councillor25: [`councillor.w25@${DOMAIN}`, "Councillor@2026!"],
} as const;

/** Each role signs in on its own page. */
export const PORTAL: Record<keyof typeof ACCOUNTS, string> = {
  citizen: "citizen", head: "department", field: "field", mayor: "mayor", commissioner: "commissioner",
  auditor: "auditor", admin: "admin", councillor6: "councillor", councillor25: "councillor",
};

/** A location inside the demo ward grid (Bathinda) — DEMO ward 25. */
export const BATHINDA_POINT = { latitude: 30.2112, longitude: 74.9431 };

export async function loginAs(browser: Browser, who: keyof typeof ACCOUNTS, opts: { geolocation?: boolean } = {}): Promise<Page> {
  const ctx = await browser.newContext(opts.geolocation ? { geolocation: BATHINDA_POINT, permissions: ["geolocation"] } : {});
  const page = await ctx.newPage();
  const [email, password] = ACCOUNTS[who];
  await page.goto(`/login/${PORTAL[who]}`);
  if (PORTAL[who] === "citizen") await page.getByRole("tab", { name: /email & password/i }).click();
  await page.fill("#email", email);
  await page.fill("#password", password);
  await page.click("button[type=submit]");
  await expect(page).not.toHaveURL(/\/login/);
  return page;
}

/** Make a real JPEG in the browser so uploads pass server-side image validation. */
export async function makeJpeg(page: Page, label: string): Promise<Buffer> {
  const dataUrl = await page.evaluate((text) => {
    const c = document.createElement("canvas");
    c.width = 640; c.height = 480;
    const g = c.getContext("2d")!;
    g.fillStyle = "#4b6584"; g.fillRect(0, 0, 640, 480);
    g.fillStyle = "#f7d794"; g.beginPath(); g.arc(320, 200, 90, 0, Math.PI * 2); g.fill();
    g.fillStyle = "#fff"; g.font = "28px sans-serif"; g.fillText(text, 40, 440);
    return c.toDataURL("image/jpeg", 0.9);
  }, label);
  return Buffer.from(dataUrl.split(",")[1], "base64");
}

/** Full name of a demo account, read from the API (so tests don't hard-code seeded names). */
export async function fullNameOf(page: Page, who: keyof typeof ACCOUNTS): Promise<string> {
  const [email, password] = ACCOUNTS[who];
  const login = await page.request.post("/api/v1/auth/login", { data: { email, password } });
  const { access_token } = await login.json();
  const me = await page.request.get("/api/v1/auth/me", { headers: { Authorization: `Bearer ${access_token}` } });
  return (await me.json()).full_name as string;
}
