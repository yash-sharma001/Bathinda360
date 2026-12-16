/**
 * API client. Access token is held in memory only; the refresh token is kept in sessionStorage
 * (cleared when the tab closes). Production hardening: move refresh to an httpOnly SameSite cookie.
 */
import { serverOrigin } from "./native";

/** "/api/v1" in the browser; "<server>/api/v1" inside the Android app. */
const base = () => `${serverOrigin()}/api/v1`;
const REFRESH_KEY = "b360.refresh";

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
const listeners = new Set<() => void>();

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  requestId?: string;
  constructor(status: number, code: string, message: string, details?: unknown, requestId?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export const tokens = {
  set(access: string, refresh: string) {
    accessToken = access;
    sessionStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    accessToken = null;
    sessionStorage.removeItem(REFRESH_KEY);
    listeners.forEach((l) => l());
  },
  hasRefresh: () => !!sessionStorage.getItem(REFRESH_KEY),
  refreshToken: () => sessionStorage.getItem(REFRESH_KEY),
  onLogout(fn: () => void) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
};

async function doRefresh(): Promise<boolean> {
  const rt = tokens.refreshToken();
  if (!rt) return false;
  const r = await fetch(`${base()}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: rt }),
  });
  if (!r.ok) {
    tokens.clear();
    return false;
  }
  const j = await r.json();
  tokens.set(j.access_token, j.refresh_token);
  return true;
}

export function ensureFreshToken(): Promise<boolean> {
  if (!refreshing) refreshing = doRefresh().finally(() => (refreshing = null));
  return refreshing;
}

type Opts = { method?: string; body?: unknown; query?: Record<string, unknown>; raw?: boolean; signal?: AbortSignal };

function qs(query?: Record<string, unknown>) {
  if (!query) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => p.append(k, String(x)));
    else p.append(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

export async function api<T = unknown>(path: string, opts: Opts = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;
  if (opts.body instanceof FormData) body = opts.body;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  if (!accessToken && tokens.hasRefresh() && retry) await ensureFreshToken();
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(`${base()}${path}${qs(opts.query)}`, { method: opts.method ?? "GET", headers, body, signal: opts.signal });
  if (res.status === 401 && retry && tokens.hasRefresh()) {
    if (await ensureFreshToken()) return api<T>(path, opts, false);
  }
  if (!res.ok) {
    let err: { code?: string; message?: string; details?: unknown; request_id?: string } = {};
    try {
      err = (await res.json()).error ?? {};
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(res.status, err.code ?? "http_error", err.message ?? res.statusText, err.details, err.request_id);
  }
  if (res.status === 204) return undefined as T;
  if (opts.raw) return (await res.blob()) as T;
  return res.json() as Promise<T>;
}

/** Fetch a protected file (e.g. evidence photo) and return an object URL. */
export async function fetchBlobUrl(url: string): Promise<string> {
  const path = url.replace(/^\/api\/v1/, "");
  const blob = await api<Blob>(path, { raw: true });
  return URL.createObjectURL(blob);
}

export async function download(path: string, query: Record<string, unknown>, fallbackName: string) {
  const blob = await api<Blob>(path, { query, raw: true });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fallbackName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
