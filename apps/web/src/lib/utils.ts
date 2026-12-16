import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import i18n from "./i18n";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const IST = "Asia/Kolkata";

function locale() {
  return { en: "en-IN", pa: "pa-IN", hi: "hi-IN" }[i18n.language as "en" | "pa" | "hi"] ?? "en-IN";
}

export function fmtDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short", timeZone: IST }).format(new Date(iso));
}

export function fmtDate(iso?: string | null) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeZone: IST }).format(new Date(iso));
}

export function fmtNumber(n?: number | null, digits = 0) {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat(locale(), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n);
}

export function fmtINR(n?: number | string | null) {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0, notation: Number(n) >= 1e7 ? "compact" : "standard" }).format(Number(n));
}

export function relTime(iso?: string | null) {
  if (!iso) return "—";
  const diff = (new Date(iso).getTime() - Date.now()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
  const abs = Math.abs(diff);
  if (abs < 60) return rtf.format(Math.round(diff), "second");
  if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  return rtf.format(Math.round(diff / 86400), "day");
}

export function hoursLabel(h?: number | null) {
  if (h === null || h === undefined) return "—";
  if (h < 48) return `${fmtNumber(h, 1)} h`;
  return `${fmtNumber(h / 24, 1)} d`;
}

export function localName(obj: { name: string; name_pa?: string | null; name_hi?: string | null } | null | undefined) {
  if (!obj) return "—";
  if (i18n.language === "pa" && obj.name_pa) return obj.name_pa;
  if (i18n.language === "hi" && obj.name_hi) return obj.name_hi;
  return obj.name;
}
