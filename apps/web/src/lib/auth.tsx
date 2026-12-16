import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ensureFreshToken, tokens } from "./api";
import type { Me, RoleCode } from "./types";
import i18n from "./i18n";

type AuthState = {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string, portal?: string) => Promise<Me>;
  loginOtp: (phone: string, code: string) => Promise<Me>;
  register: (data: Record<string, unknown>) => Promise<Me>;
  logout: () => Promise<void>;
  can: (perm: string) => boolean;
  refreshMe: () => Promise<void>;
};

const Ctx = createContext<AuthState | null>(null);

export const STAFF_ROLES: RoleCode[] = ["SUPER_ADMIN", "MAYOR", "COMMISSIONER", "DEPARTMENT_HEAD", "FIELD_OFFICER", "AUDITOR", "COUNCILLOR"];

export function homeFor(user: Me): string {
  if (user.role.code === "CITIZEN") return "/citizen";
  if (user.role.code === "COUNCILLOR") return user.ward ? `/app/wards/${user.ward.id}` : "/app/complaints";
  return "/app";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const loadMe = useCallback(async () => {
    const me = await api<Me>("/auth/me");
    setUser(me);
    if (me.preferred_language && i18n.language !== me.preferred_language && !localStorage.getItem("b360.lang")) {
      void i18n.changeLanguage(me.preferred_language);
    }
    return me;
  }, []);

  useEffect(() => {
    (async () => {
      try {
        if (tokens.hasRefresh() && (await ensureFreshToken())) await loadMe();
      } catch {
        tokens.clear();
      } finally {
        setLoading(false);
      }
    })();
    const off = tokens.onLogout(() => {
      setUser(null);
      qc.clear();
    });
    return () => {
      off();
    };
  }, [loadMe, qc]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      login: async (email, password, portal) => {
        const t = await api<{ access_token: string; refresh_token: string }>("/auth/login", { method: "POST", body: { email, password, portal } });
        tokens.set(t.access_token, t.refresh_token);
        qc.clear();
        return loadMe();
      },
      loginOtp: async (phone, code) => {
        const t = await api<{ access_token: string; refresh_token: string }>("/auth/otp/verify", { method: "POST", body: { phone, code } });
        tokens.set(t.access_token, t.refresh_token);
        qc.clear();
        return loadMe();
      },
      register: async (data) => {
        const t = await api<{ access_token: string; refresh_token: string }>("/auth/register", { method: "POST", body: data });
        tokens.set(t.access_token, t.refresh_token);
        return loadMe();
      },
      logout: async () => {
        const rt = tokens.refreshToken();
        try {
          if (rt) await api("/auth/logout", { method: "POST", body: { refresh_token: rt } });
        } finally {
          tokens.clear();
        }
      },
      can: (perm) => !!user?.permissions.includes(perm),
      refreshMe: async () => {
        await loadMe();
      },
    }),
    [user, loading, loadMe, qc],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
