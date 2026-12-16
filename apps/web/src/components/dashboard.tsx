import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import { BATHINDA_OUTLINE } from "@/lib/brand";
import { cn } from "@/lib/utils";

/**
 * Role hero band. Each role gets its own surface so the dashboards read as different workspaces:
 * mayor = navy with saffron glow, commissioner = navy-800 control strip, department = saffron tint,
 * field = compact navy card, auditor = slate, admin = graphite, councillor = saffron-to-navy.
 */
export type HeroVariant = "mayor" | "commissioner" | "department" | "field" | "auditor" | "admin" | "councillor";

const HERO: Record<HeroVariant, string> = {
  mayor: "bg-navy-950 text-white",
  commissioner: "bg-navy-900 text-white",
  department: "bg-gradient-to-r from-brand-50 via-white to-white text-navy-900 border-b border-brand-100",
  field: "bg-navy-950 text-white",
  auditor: "bg-slate-800 text-white",
  admin: "bg-[#1b1f27] text-white",
  councillor: "bg-gradient-to-br from-brand-700 via-brand-800 to-navy-950 text-white",
};

export function Hero({ variant, children, className }: { variant: HeroVariant; children: ReactNode; className?: string }) {
  return (
    <section className={cn("relative -mx-4 -mt-6 mb-6 overflow-hidden px-4 py-7 md:-mx-8 md:-mt-8 md:px-8", HERO[variant], className)}>
      {(variant === "mayor" || variant === "councillor") && (
        <>
          <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 size-[420px] rounded-full bg-brand-500/25 blur-3xl" />
          <svg aria-hidden viewBox="0 0 100 100" className="pointer-events-none absolute -right-6 top-1/2 hidden h-[260%] -translate-y-1/2 opacity-[0.07] lg:block">
            <path d={BATHINDA_OUTLINE} fill="#fff" />
          </svg>
        </>
      )}
      {variant === "commissioner" && <div aria-hidden className="absolute inset-x-0 bottom-0 h-1 bg-gradient-to-r from-brand-500 via-brand-400 to-transparent" />}
      <div className="relative mx-auto max-w-[1440px]">{children}</div>
    </section>
  );
}

/** A large number on a dark hero, with an optional delta and caption. */
export function HeroStat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "warn" | "bad" | "good" }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3.5 backdrop-blur-sm">
      <p className="text-[12px] font-medium uppercase tracking-wider text-navy-300">{label}</p>
      <p className={cn("tnum mt-1 text-[30px] font-semibold leading-none tracking-tight",
        tone === "bad" ? "text-red-300" : tone === "warn" ? "text-amber-300" : tone === "good" ? "text-emerald-300" : "text-white")}>{value}</p>
      {sub && <div className="mt-1.5 text-xs text-navy-200 [&_*]:!text-inherit">{sub}</div>}
    </div>
  );
}

/** Clickable work-queue counter for operational roles. */
export function ActionCard({ to, label, value, hint, icon: Icon, tone = "brand" }: {
  to: string; label: string; value: ReactNode; hint?: string; icon: React.ElementType; tone?: "brand" | "critical" | "warning" | "accent" | "good";
}) {
  const tones = {
    brand: "bg-brand-500 text-white",
    critical: "bg-critical text-white",
    warning: "bg-amber-400 text-navy-950",
    accent: "bg-accent-500 text-white",
    good: "bg-emerald-600 text-white",
  };
  return (
    <Link to={to} className="group flex items-center gap-4 rounded-[var(--radius-card)] border border-slate-200 bg-white p-4 shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-[var(--shadow-pop)]">
      <span className={cn("flex size-12 shrink-0 items-center justify-center rounded-xl", tones[tone])}><Icon className="size-6" /></span>
      <span className="min-w-0 flex-1">
        <span className="tnum block text-[28px] font-semibold leading-none tracking-tight text-navy-900">{value}</span>
        <span className="mt-1 block text-sm font-medium text-navy-800">{label}</span>
        {hint && <span className="block truncate text-xs text-slate-500">{hint}</span>}
      </span>
      <ArrowUpRight className="size-4 text-slate-300 transition group-hover:text-brand-600" />
    </Link>
  );
}

/** Thin horizontal meter (0–100) with the value written beside it. */
export function Meter({ value, max = 100, tone = "brand", label }: { value: number | null; max?: number; tone?: "brand" | "critical" | "good" | "accent"; label?: string }) {
  const pct = value == null ? 0 : Math.max(0, Math.min(100, (value / (max || 1)) * 100));
  const bar = { brand: "bg-brand-500", critical: "bg-critical", good: "bg-emerald-600", accent: "bg-accent-500" }[tone];
  return (
    <div className="flex min-w-12 flex-1 items-center gap-2" title={label}>
      <div className="h-1.5 flex-1 rounded-full bg-slate-100"><div className={cn("h-full rounded-full", bar)} style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export function greeting(d = new Date()) {
  const h = d.getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export function todayLabel(d = new Date()) {
  return d.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}
