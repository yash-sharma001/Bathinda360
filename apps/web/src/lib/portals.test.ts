import { describe, expect, it } from "vitest";
import { PORTALS, portalByKey, portalForRole } from "./portals";
import type { RoleCode } from "./types";

const ROLES: RoleCode[] = ["CITIZEN", "MAYOR", "COMMISSIONER", "DEPARTMENT_HEAD", "FIELD_OFFICER", "COUNCILLOR", "AUDITOR", "SUPER_ADMIN"];

describe("sign-in portals", () => {
  it("gives every role exactly one sign-in page", () => {
    for (const role of ROLES) expect(PORTALS.filter((p) => p.role === role)).toHaveLength(1);
    expect(new Set(PORTALS.map((p) => p.key)).size).toBe(PORTALS.length);
  });

  it("uses the same portal keys the API accepts", () => {
    // Mirrors PORTAL_PATTERN in apps/api/app/schemas/auth.py
    const apiKeys = ["citizen", "mayor", "commissioner", "department", "field", "councillor", "auditor", "admin"];
    expect(PORTALS.map((p) => p.key).sort()).toEqual([...apiKeys].sort());
  });

  it("lists only fictional demo accounts on the reserved .example domain", () => {
    for (const p of PORTALS) for (const a of p.demo) expect(a.email).toMatch(/@demo\.bathinda360\.example$/);
  });

  it("looks portals up by key and by role", () => {
    expect(portalByKey("mayor")?.role).toBe("MAYOR");
    expect(portalByKey("nope")).toBeUndefined();
    expect(portalByKey(undefined)).toBeUndefined();
    expect(portalForRole("FIELD_OFFICER")?.key).toBe("field");
    expect(portalForRole("COUNCILLOR")?.key).toBe("councillor");
  });
});
