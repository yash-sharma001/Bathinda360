import { Capacitor } from "@capacitor/core";

/** Native (Android APK) support. In the browser the app talks to its own origin; inside the APK the screens are
 * bundled, so the app must be told which Bathinda 360 server to use. Default comes from VITE_SERVER_ORIGIN at
 * build time and can be changed in the app (Server settings). */
const KEY = "b360.server";

export const isNative = () => Capacitor.isNativePlatform();

export function serverOrigin(): string {
  if (!isNative()) return "";
  return (localStorage.getItem(KEY) ?? import.meta.env.VITE_SERVER_ORIGIN ?? "").replace(/\/+$/, "");
}

export function normaliseOrigin(input: string): string {
  let v = input.trim().replace(/\/+$/, "");
  if (v && !/^https?:\/\//i.test(v)) v = `http://${v}`;
  return v;
}

export function setServerOrigin(origin: string) {
  localStorage.setItem(KEY, normaliseOrigin(origin));
}

/** Check that the address answers like a Bathinda 360 server (public, no personal data). */
export async function testServer(origin: string): Promise<{ ok: boolean; message: string }> {
  const o = normaliseOrigin(origin);
  if (!o) return { ok: false, message: "Enter the server address." };
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 6000);
  try {
    const r = await fetch(`${o}/api/v1/public/service-links`, { signal: ctrl.signal });
    if (!r.ok) return { ok: false, message: `The server answered with an error (${r.status}).` };
    const j = await r.json();
    return Array.isArray(j.items) ? { ok: true, message: "Connected to Bathinda 360." } : { ok: false, message: "That address is not a Bathinda 360 server." };
  } catch {
    return { ok: false, message: "Could not reach the server. Check the address and that the phone is on the same network." };
  } finally {
    clearTimeout(timer);
  }
}
