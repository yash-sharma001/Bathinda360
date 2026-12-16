import { Building2, Crown, HardHat, Landmark, MapPinned, ServerCog, ShieldCheck, UserRound } from "lucide-react";
import type { RoleCode } from "./types";

export type PortalKey = "citizen" | "mayor" | "commissioner" | "department" | "field" | "councillor" | "auditor" | "admin";

export type Portal = {
  key: PortalKey;
  role: RoleCode;
  title: string;
  who: string;
  blurb: string;
  icon: React.ElementType;
  /** Tailwind classes for the portal's hero panel. */
  panel: string;
  accent: string;
  demo: { label: string; email: string; password: string }[];
};

const D = "demo.bathinda360.example";

/**
 * Each role signs in on its own page. The page sends its key to the API, which refuses accounts of any other role.
 * The demo accounts listed are fictional and exist only in demo builds.
 */
export const PORTALS: Portal[] = [
  {
    key: "citizen", role: "CITIZEN", title: "Citizen sign-in", who: "Residents of Bathinda",
    blurb: "Report a civic problem, follow it until it is fixed and rate the service. Sign in with a one-time code on your mobile.",
    icon: UserRound, panel: "from-brand-500 to-brand-700", accent: "text-brand-100",
    demo: [{ label: "Demo citizen (mobile 9000000001)", email: `citizen@${D}`, password: "Citizen@2026!" }],
  },
  {
    key: "mayor", role: "MAYOR", title: "Mayor’s Office", who: "Mayor of Bathinda",
    blurb: "City-wide performance, ward and department scorecards, approving ward project proposals and funds, and the AI assistant.",
    icon: Crown, panel: "from-navy-800 to-navy-950", accent: "text-brand-300",
    demo: [{ label: "Mayor (demo account)", email: `mayor@${D}`, password: "Mayor@2026!" }],
  },
  {
    key: "commissioner", role: "COMMISSIONER", title: "Commissioner’s console", who: "Municipal Commissioner — the Corporation’s appointed chief executive (not a ward councillor)",
    blurb: "Operational command across every department: triage, assignment, SLA breaches, escalations, departments and categories.",
    icon: Landmark, panel: "from-navy-700 to-navy-900", accent: "text-brand-300",
    demo: [{ label: "Commissioner (demo)", email: `commissioner@${D}`, password: "Commissioner@2026!" }],
  },
  {
    key: "department", role: "DEPARTMENT_HEAD", title: "Department desk", who: "Heads of department",
    blurb: "Review incoming complaints, manage officer availability and auto-assignment, check work proof and send back rework.",
    icon: Building2, panel: "from-brand-600 to-navy-900", accent: "text-brand-200",
    demo: [
      { label: "Head — Sanitation & Solid Waste (demo)", email: `head.sanitation@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Roads & Buildings (demo)", email: `head.roads@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Water Supply & Sewerage (demo)", email: `head.watersewer@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Streetlights & Electrical (demo)", email: `head.streetlight@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Public Health (demo)", email: `head.health@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Horticulture & Parks (demo)", email: `head.horticulture@${D}`, password: "DeptHead@2026!" },
      { label: "Head — Enforcement (Encroachment) (demo)", email: `head.enforcement@${D}`, password: "DeptHead@2026!" },
    ],
  },
  {
    key: "field", role: "FIELD_OFFICER", title: "Field officer app", who: "Field staff",
    blurb: "Your jobs for the day, most urgent first. Start work, upload an after-work photo and mark the job done.",
    icon: HardHat, panel: "from-amber-500 to-brand-700", accent: "text-amber-100",
    demo: [{ label: "Field officer — Streetlights (demo)", email: `fo.streetlight1@${D}`, password: "Field@2026!" }],
  },
  {
    key: "councillor", role: "COUNCILLOR", title: "Ward councillor (MC)", who: "Elected ward councillors (MC) — one per ward, each sees only their own ward",
    blurb: "Everything in your ward: complaints and confirming finished work, garbage collection, roads and drains, and proposing development works to the Mayor.",
    icon: MapPinned, panel: "from-brand-700 to-navy-950", accent: "text-brand-200",
    demo: [
      { label: "Councillor — Ward 06 (demo)", email: `councillor.w06@${D}`, password: "Councillor@2026!" },
      { label: "Councillor — Ward 25 (demo)", email: `councillor.w25@${D}`, password: "Councillor@2026!" },
    ],
  },
  {
    key: "auditor", role: "AUDITOR", title: "Assurance desk", who: "Internal audit",
    blurb: "Read-only access to performance records, the audit trail and integration status. No personal contact data.",
    icon: ShieldCheck, panel: "from-slate-600 to-slate-900", accent: "text-emerald-300",
    demo: [{ label: "Auditor (demo)", email: `auditor@${D}`, password: "Auditor@2026!" }],
  },
  {
    key: "admin", role: "SUPER_ADMIN", title: "System console", who: "Platform administrators",
    blurb: "Users and roles, SLA rules, settings, integrations and the audit log.",
    icon: ServerCog, panel: "from-zinc-700 to-zinc-950", accent: "text-brand-300",
    demo: [{ label: "Super admin (demo)", email: `admin@${D}`, password: "Admin@2026!" }],
  },
];

export const portalByKey = (k?: string) => PORTALS.find((p) => p.key === k);
export const portalForRole = (role?: RoleCode) => PORTALS.find((p) => p.role === role);
