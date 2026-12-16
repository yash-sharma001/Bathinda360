import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Megaphone, Phone, BarChart3, Camera, CheckCircle2, ExternalLink, FlaskConical, MapPin, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtNumber } from "@/lib/utils";
import { MayorPortrait } from "@/components/domain";
import { UpdateCard } from "@/components/updates";
import type { CityUpdatePage } from "@/lib/types";
import { BATHINDA_OUTLINE, PITCH } from "@/lib/brand";

type PublicSummary = { kpis: { received: number; resolved: number; avg_resolution_hours: number | null; sla_compliance_pct: number | null }; provenance: { includes_demo_data: boolean } };
type Links = { items: { label: string; url: string; authority: string }[] };

export default function Landing() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const summary = useQuery({ queryKey: ["public", "summary"], queryFn: () => api<PublicSummary>("/public/overview", { query: { period: "30d" } }) });
  const links = useQuery({ queryKey: ["public", "links"], queryFn: () => api<Links>("/public/service-links") });
  const reportHref = user?.role.code === "CITIZEN" ? "/citizen/report" : user ? "/app" : "/login/citizen";
  const k = summary.data?.kpis;

  const steps = [
    { icon: Camera, title: t("landing.step1"), body: t("landing.step1b") },
    { icon: Sparkles, title: t("landing.step2"), body: t("landing.step2b") },
    { icon: UserCheck, title: t("landing.step3"), body: t("landing.step3b") },
    { icon: CheckCircle2, title: t("landing.step4"), body: t("landing.step4b") },
  ];

  return (
    <div>
      <section className="relative overflow-hidden bg-navy-950 text-white">
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.07]" style={{ backgroundImage: "radial-gradient(circle at 1px 1px, white 1px, transparent 0)", backgroundSize: "28px 28px" }} />
        <div aria-hidden className="pointer-events-none absolute -right-32 -top-32 size-[520px] rounded-full bg-brand-500/20 blur-3xl" />
        <svg aria-hidden viewBox="0 0 100 100" className="pointer-events-none absolute -right-20 top-1/2 hidden h-[130%] -translate-y-1/2 opacity-[0.06] lg:block"><path d={BATHINDA_OUTLINE} fill="#fff" /></svg>
        <div className="relative mx-auto grid max-w-7xl gap-12 px-4 py-16 md:px-6 md:py-24 lg:grid-cols-[1.2fr_1fr]">
          <div>
            {PITCH.enabled && (
              <div className="mb-6 inline-flex items-center gap-3 rounded-full border border-white/10 bg-white/[0.05] py-1.5 pl-1.5 pr-4">
                <MayorPortrait className="size-9 text-xs" ring={false} />
                <span className="text-left leading-tight"><span className="block text-[11px] uppercase tracking-wider text-brand-300">{PITCH.initiativeLabel}</span><span className="block text-sm font-medium">{PITCH.mayorName}</span></span>
              </div>
            )}
            <Badge tone="navy" className="mb-5 block w-fit bg-white/10 ring-white/20 text-brand-300">{t("brand.tagline")}</Badge>
            <h1 className="max-w-2xl text-4xl font-semibold leading-[1.1] tracking-tight md:text-5xl">{t("landing.heroTitle")}</h1>
            <p className="mt-5 max-w-xl text-[17px] leading-relaxed text-navy-200">{t("landing.heroBody")}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild size="lg"><Link to={reportHref}><MapPin /> {t("landing.report")}</Link></Button>
              <Button asChild size="lg" variant="outline" className="border-white/25 bg-white/5 text-white hover:bg-white/10 hover:text-white"><Link to="/transparency"><BarChart3 /> {t("landing.seePublic")}</Link></Button>
            </div>
            <p className="mt-6 flex items-center gap-2 text-xs text-navy-300"><ShieldCheck className="size-4 text-brand-300" />{t("brand.proposal")}</p>
          </div>
          <Card className="self-center border-white/10 bg-white/[0.04] p-6 text-white shadow-none backdrop-blur">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium text-navy-200">Last 30 days — public service performance</p>
              {summary.data?.provenance.includes_demo_data && <Badge tone="demo" className="text-[10px]">DEMO DATA</Badge>}
            </div>
            <div className="mt-5 grid grid-cols-2 gap-4">
              {[
                ["Complaints received", fmtNumber(k?.received)],
                ["Resolved", fmtNumber(k?.resolved)],
                ["Avg. resolution", k?.avg_resolution_hours != null ? `${fmtNumber(k.avg_resolution_hours / 24, 1)} days` : "—"],
                ["Resolved within SLA", k?.sla_compliance_pct != null ? `${fmtNumber(k.sla_compliance_pct, 0)}%` : "—"],
              ].map(([label, v]) => (
                <div key={label} className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
                  <p className="text-xs text-navy-300">{label}</p>
                  <p className="tnum mt-1 text-2xl font-semibold">{summary.isLoading ? "…" : v}</p>
                </div>
              ))}
            </div>
            <Link to="/transparency" className="mt-5 inline-flex items-center gap-1 text-sm font-medium text-brand-300 hover:underline">Open transparency portal <ArrowRight className="size-4" /></Link>
          </Card>
        </div>
      </section>

      {PITCH.enabled && (
        <section className="border-b border-brand-100 bg-gradient-to-b from-brand-50 to-white">
          <div className="mx-auto grid max-w-7xl items-center gap-10 px-4 py-14 md:px-6 lg:grid-cols-[320px_1fr]">
            <figure className="mx-auto w-full max-w-[320px]">
              <MayorPortrait className="aspect-square size-auto w-full rounded-3xl text-6xl shadow-[var(--shadow-pop)]" ring={false} />
              <figcaption className="mt-4 text-center">
                <p className="text-lg font-semibold text-navy-900">{PITCH.mayorName}</p>
                <p className="text-sm text-slate-500">{PITCH.mayorTitle}</p>
              </figcaption>
            </figure>
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-700">{PITCH.initiativeLabel}</p>
              <h2 className="mt-2 max-w-3xl text-2xl font-semibold leading-snug tracking-tight text-navy-900 md:text-[32px]">{PITCH.initiativeTitle}</h2>
              <div className="mt-5 max-w-3xl space-y-3 text-[16px] leading-relaxed text-slate-700">
                {PITCH.initiativeBody.map((p) => <p key={p}>{p}</p>)}
              </div>
              <ul className="mt-6 grid gap-3 sm:grid-cols-3">
                {PITCH.initiativePoints.map((p) => (
                  <li key={p} className="flex items-start gap-2 rounded-xl border border-brand-100 bg-white px-4 py-3 text-sm font-medium text-navy-800"><CheckCircle2 className="mt-0.5 size-4 shrink-0 text-brand-600" />{p}</li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}

      <LatestUpdates />

      <section className="mx-auto max-w-7xl px-4 py-16 md:px-6">
        <h2 className="text-2xl font-semibold tracking-tight">{t("landing.howTitle")}</h2>
        <div className="mt-8 grid gap-4 md:grid-cols-4">
          {steps.map((s, i) => (
            <Card key={s.title} className="p-5">
              <div className="flex items-center gap-3">
                <span className="flex size-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600"><s.icon className="size-[18px]" /></span>
                <span className="text-xs font-semibold text-slate-400">0{i + 1}</span>
              </div>
              <h3 className="mt-4 font-semibold">{s.title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{s.body}</p>
            </Card>
          ))}
        </div>
      </section>

      <section className="border-y border-slate-200 bg-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 md:px-6 lg:grid-cols-2">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">{t("landing.existingTitle")}</h2>
            <p className="mt-3 text-slate-600">{t("landing.existingBody")}</p>
            <ul className="mt-6 divide-y divide-slate-100 rounded-xl border border-slate-200">
              {(links.data?.items ?? []).map((l) => (
                <li key={l.url}>
                  <a href={l.url} target="_blank" rel="noopener noreferrer" className="flex items-center justify-between gap-4 px-4 py-3 hover:bg-slate-50">
                    <span>
                      <span className="block text-sm font-medium text-navy-900">{l.label}</span>
                      <span className="text-xs text-slate-500">{l.authority}</span>
                    </span>
                    <ExternalLink className="size-4 shrink-0 text-slate-400" />
                  </a>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl border border-amber-300 bg-amber-50 p-6 demo-hatch">
            <div className="flex items-center gap-2 text-amber-900"><FlaskConical className="size-5" /><h2 className="text-lg font-semibold">{t("landing.statusTitle")}</h2></div>
            <p className="mt-3 text-sm leading-relaxed text-amber-950">{t("landing.statusBody")}</p>
            <div className="mt-5 grid gap-2 text-sm">
              {[
                ["Complaint workflow, roles, SLA, audit", "Working"],
                ["AI-assisted triage (rule-based, offline)", "Working"],
                ["Analytics, maps, transparency", "Working on demo data"],
                ["MC e-Services / mSeva / BDA integration", "Mock adapter — not connected"],
                ["WhatsApp: complaints, updates, jobs, reports", "Demo simulator — not connected"],
                ["SMS / email notifications", "Disabled — not sent"],
                ["Official ward boundaries", "Not supplied — demo grid used"],
              ].map(([a, b]) => (
                <div key={a} className="flex items-center justify-between gap-3 rounded-lg bg-white/70 px-3 py-2">
                  <span className="text-navy-800">{a}</span>
                  <Badge tone={b === "Working" ? "good" : b.startsWith("Working") ? "info" : "warning"}>{b}</Badge>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

function LatestUpdates() {
  const q = useQuery({ queryKey: ["public", "updates", "landing"], queryFn: () => api<CityUpdatePage>("/public/announcements", { query: { page_size: 3 } }) });
  if (!q.data?.items.length) return null;
  return (
    <section className="border-b border-slate-200 bg-white">
      <div className="mx-auto max-w-7xl px-4 py-12 md:px-6">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-brand-700"><Megaphone className="size-4" />Bathinda Info Center</p>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight text-navy-900">Latest from Bathinda</h2>
          </div>
          <div className="flex gap-2">
            <Button asChild variant="outline"><Link to="/info?tab=helplines"><Phone />Helplines</Link></Button>
            <Button asChild><Link to="/info">All updates <ArrowRight /></Link></Button>
          </div>
        </div>
        <div className="grid gap-3 lg:grid-cols-3">
          {q.data.items.map((u) => <UpdateCard key={u.id} u={u} compact to={`/info/updates/${u.id}`} />)}
        </div>
      </div>
    </section>
  );
}
