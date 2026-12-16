import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import "@/lib/i18n";
import { AuthProvider } from "@/lib/auth";
import { tokens } from "@/lib/api";
import PortalLogin from "./PortalLogin";

type Handler = (body: Record<string, unknown>) => { status: number; json: unknown };

const CITIZEN_ME = {
  id: "u1", email: "citizen@demo.bathinda360.example", full_name: "Demo Citizen", phone: "9000000001",
  role: { code: "CITIZEN", name: "Citizen" }, permissions: [], department: null, ward: null, preferred_language: "en", is_demo: true,
};

let routes: Record<string, Handler>;
let calls: { path: string; body: Record<string, unknown> }[];

beforeEach(() => {
  calls = [];
  routes = { "/api/v1/auth/me": () => ({ status: 200, json: CITIZEN_ME }) };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.split("?")[0];
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    calls.push({ path, body });
    const h = routes[path];
    const r = h ? h(body) : { status: 404, json: { error: { code: "not_found", message: "Not found" } } };
    return new Response(JSON.stringify(r.json), { status: r.status, headers: { "Content-Type": "application/json" } });
  }));
});

afterEach(() => {
  tokens.clear();
  vi.unstubAllGlobals();
  localStorage.clear();
});

function renderAt(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<p>Sign-in hub</p>} />
            <Route path="/login/:portal" element={<PortalLogin />} />
            <Route path="/citizen" element={<p>Citizen home</p>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("role sign-in pages", () => {
  it("sends the page's portal key with the password login", async () => {
    routes["/api/v1/auth/login"] = () => ({ status: 200, json: { access_token: "a", refresh_token: "r" } });
    routes["/api/v1/auth/me"] = () => ({ status: 200, json: { ...CITIZEN_ME, role: { code: "MAYOR", name: "Mayor" } } });
    renderAt("/login/mayor");
    expect(await screen.findByRole("heading", { name: "Mayor’s Office" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/email/i), "mayor@demo.bathinda360.example");
    await userEvent.type(screen.getByLabelText(/password/i), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const login = calls.find((c) => c.path === "/api/v1/auth/login");
    expect(login?.body).toMatchObject({ email: "mayor@demo.bathinda360.example", portal: "mayor" });
  });

  it("explains a wrong-portal refusal and links to the right page", async () => {
    routes["/api/v1/auth/login"] = () => ({
      status: 403,
      json: { error: { code: "wrong_portal", message: "This account must use the citizen sign-in page.", details: { portal: "citizen" } } },
    });
    renderAt("/login/mayor");
    await userEvent.type(await screen.findByLabelText(/email/i), "citizen@demo.bathinda360.example");
    await userEvent.type(screen.getByLabelText(/password/i), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("citizen sign-in page");
    expect(screen.getByRole("link", { name: "Go to Citizen sign-in" })).toHaveAttribute("href", "/login/citizen");
  });

  it("citizen OTP: shows the demo code (no SMS claimed) and signs in", async () => {
    routes["/api/v1/auth/otp/request"] = () => ({ status: 200, json: { sent: false, channel: "DEMO", demo_code: "123456", message: "Demo mode" } });
    routes["/api/v1/auth/otp/verify"] = (b) =>
      b.code === "123456" ? { status: 200, json: { access_token: "a", refresh_token: "r" } } : { status: 401, json: { error: { code: "invalid_otp", message: "Wrong code" } } };
    renderAt("/login/citizen");
    expect(await screen.findByRole("tab", { name: /Mobile OTP/ })).toHaveAttribute("aria-selected", "true");
    const send = screen.getByRole("button", { name: /Send one-time code/ });
    expect(send).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Mobile number/), "9000000001");
    await userEvent.click(send);
    expect(await screen.findByTestId("demo-otp")).toHaveTextContent("123456");
    expect(screen.getByText(/no SMS was sent/i)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/6-digit code/), "123456");
    await userEvent.click(screen.getByRole("button", { name: /Verify and sign in/ }));
    expect(await screen.findByText("Citizen home")).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/api/v1/auth/otp/verify")?.body).toEqual({ phone: "9000000001", code: "123456" });
  });

  it("sends an unknown portal back to the sign-in hub", async () => {
    renderAt("/login/not-a-role");
    expect(await screen.findByText("Sign-in hub")).toBeInTheDocument();
  });
});
