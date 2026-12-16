import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Bot, Building2, Download, FileText, Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import { ChartCard, Legend, SERIES, TrendChart } from "@/components/charts";
import { Hero, HeroStat, Meter, greeting, todayLabel } from "@/components/dashboard";
import { MapView, type MapPoint } from "@/components/MapView";
import { Delta, DemoTag, MayorPortrait, ProvenanceBar, StatusBadge } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, ErrorState, Select, Skeleton } from "@/components/ui";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PITCH } from "@/lib/brand";
import type { Overview, WardMatrix, WardMatrixRow } from "@/lib/types";
import { cn, fmtINR, fmtNumber, hoursLabel, relTime } from "@/lib/utils";
import type { GisPoint } from "../CommandCentre";
import type { Project } from "../Projects";
import { ApprovalsInbox } from "@/components/projects";

const PERIODS = [
  { v: "7d", l: "Last 7 days" },
  { v: "30d", l: "Last 30 days" },
  { v: "90d", l: "Last 90 days" },
  { v: "this_month", l: "This month" },
  { v: "last_month", l: "Last month" },
];

const ASK = [
  "Which ward has the most unresolved complaints?",
  "Show overdue sewerage issues",
  "Compare this month with last month",
  "Which department is slowest to resolve?",
];

type Projects = { items: Project[]; totals: { count: number; budget: number; spent: number; delayed: number; at_risk: number; completed: number }; provenance: { includes_demo_data: boolean } };

/** Wards with at least this many complaints in the period are ranked; quieter wards are left out of league tables. */
const MIN_VOLUME = 5;

function WardRow({ r, metric }: { r: WardMatrixRow; metric: "attention" | "best" }) {
  return (
    <li>
      <Link to={`/app/wards/${r.ward_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
        <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-lg text-xs font-bold", metric === "attention" ? "bg-red-50 text-red-700" : "bg-emerald-50 text-good-text")}>{r.ward_number}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-navy-900">{r.ward_name}</span>
          <span className="block truncate text-xs text-slate-500">{r.councillor ?? "No councillor on record"}{r.top_category ? ` · mostly ${r.top_category}` : ""}</span>
        </span>
        <span className="w-28 text-right">
          <span className="tnum block text-sm font-semibold text-navy-900">{r.sla_compliance_pct == null ? "—" : `${r.sla_compliance_pct}%`} <span className="text-xs font-normal text-slate-500">SLA</span></span>
          <span className={cn("tnum block text-xs", r.overdue_now ? "text-red-700" : "text-slate-500")}>{r.overdue_now} overdue</span>
        </span>
      </Link>
    </li>
  );
}

export default function MayorHome() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [period, setPeriod] = useState("30d");
  const ov = useQuery({ queryKey: ["overview", period], queryFn: () => api<Overview>("/analytics/overview", { query: { period } }), refetchInterval: 60_000 });
  const wm = useQuery({ queryKey: ["ward-matrix", period], queryFn: () => api<WardMatrix>("/analytics/ward-matrix", { query: { period } }) });
  const pj = useQuery({ queryKey: ["projects", "mayor"], queryFn: () => api<Projects>("/projects"), enabled: can("projects:read") });
  const pts = useQuery({ queryKey: ["gis-complaints", "open"], queryFn: () => api<{ items: GisPoint[] }>("/gis/complaints", { query: { status: ["OPEN"], period: "all" } }), enabled: can("gis:read") });

  const d = ov.data, k = d?.kpis, pk = d?.previous_kpis;
  const ranked = useMemo(() => (wm.data?.rows ?? []).filter((r) => r.received >= MIN_VOLUME && r.sla_compliance_pct != null), [wm.data]);
  const attention = useMemo(() => [...ranked].sort((a, b) => b.overdue_now - a.overdue_now || (a.sla_compliance_pct ?? 0) - (b.sla_compliance_pct ?? 0)).slice(0, 5), [ranked]);
  const best = useMemo(() => [...ranked].sort((a, b) => (b.sla_compliance_pct ?? 0) - (a.sla_compliance_pct ?? 0) || a.overdue_now - b.overdue_now).slice(0, 5), [ranked]);
  const depts = useMemo(() => [...(d?.by_department ?? [])].sort((a, b) => b.overdue - a.overdue), [d]);
  const maxOverdue = Math.max(1, ...depts.map((x) => x.overdue));
  const points: MapPoint[] = useMemo(() => (pts.data?.items ?? []).map((p) => ({
    id: p.id, lat: p.lat, lng: p.lng, color: p.overdue ? "#dc3c3d" : p.status === "SUBMITTED" ? "#f2a600" : "#2456d6", title: `${p.reference_no} · ${p.title}`, onClick: () => nav(`/app/complaints/${p.id}`),
  })), [pts.data, nav]);
  const live = pj.data?.items.filter((p) => p.status === "IN_PROGRESS") ?? [];
  const utilisation = pj.data && pj.data.totals.budget ? Math.round((pj.data.totals.spent / pj.data.totals.budget) * 100) : null;
  const resolvedTrend = k && pk && pk.resolved ? Math.round(((k.resolved - pk.resolved) / pk.resolved) * 100) : null;

  if (ov.error) return <ErrorState error={ov.error} onRetry={() => ov.refetch()} />;

  return (
    <div>
      <Hero variant="mayor">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-5">
            <MayorPortrait className="size-20 text-2xl md:size-24" />
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-300">Mayor’s Office · Municipal Corporation Bathinda</p>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-[32px]">
                <span lang="pa" className="text-brand-300">ਸਤ ਸ੍ਰੀ ਅਕਾਲ</span>, {PITCH.enabled ? PITCH.mayorShort : "Mayor"}
              </h1>
              <p className="mt-1 text-sm text-navy-200">{greeting()} · {todayLabel()}</p>
              {PITCH.enabled && <p className="mt-0.5 text-xs text-navy-300">{PITCH.mayorName} · {PITCH.mayorTitle}</p>}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-40 border-white/15 bg-white/10 text-white [&>option]:text-navy-900" aria-label="Reporting period">
              {PERIODS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
            </Select>
            {can("reports:export") && (
              <Button variant="outline" className="border-white/20 bg-transparent text-white hover:bg-white/10" onClick={() => download("/analytics/report.csv", { period }, `bathinda360-mayor-report-${period}.csv`)}>
                <Download />CSV
              </Button>
            )}
            <Button asChild className="bg-white text-navy-900 hover:bg-brand-50"><Link to={`/app/reports?period=${period}`}><FileText />Report (PDF)</Link></Button>
          </div>
        </div>

        <div className="mt-7 grid grid-cols-2 gap-3 lg:grid-cols-5">
          {!k || !pk ? Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-[104px] bg-white/10" />) : (
            <>
              <HeroStat label="Complaints received" value={fmtNumber(k.received)} sub={<Delta current={k.received} previous={pk.received} invert />} />
              <HeroStat label="Resolved" value={fmtNumber(k.resolved)} tone="good" sub={<Delta current={k.resolved} previous={pk.resolved} />} />
              <HeroStat label="Overdue right now" value={fmtNumber(k.overdue_now)} tone={k.overdue_now ? "bad" : "good"} sub={`${fmtNumber(k.open_now)} open · ${k.critical_open} critical`} />
              <HeroStat label="Resolved within SLA" value={k.sla_compliance_pct == null ? "—" : `${k.sla_compliance_pct}%`} tone={(k.sla_compliance_pct ?? 0) < 70 ? "warn" : undefined} sub={<Delta current={k.sla_compliance_pct} previous={pk.sla_compliance_pct} suffix=" pts" />} />
              <HeroStat label="Citizen rating" value={k.avg_rating == null ? "—" : `${k.avg_rating.toFixed(1)}★`} sub={`${k.feedback_count} ratings · avg fix ${hoursLabel(k.avg_resolution_hours)}`} />
            </>
          )}
        </div>
        {resolvedTrend != null && (
          <p className="mt-4 flex items-center gap-2 text-sm text-navy-200">
            {resolvedTrend >= 0 ? <TrendingUp className="size-4 text-emerald-300" /> : <TrendingDown className="size-4 text-red-300" />}
            The corporation resolved <span className="font-semibold text-white">{Math.abs(resolvedTrend)}% {resolvedTrend >= 0 ? "more" : "fewer"}</span> complaints than in the previous period of the same length.
          </p>
        )}
      </Hero>

      <ProvenanceBar p={d?.provenance} period={d?.period} />

      {can("projects:approve") && <ApprovalsInbox className="mt-5" />}

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <div><CardTitle>Wards that need your attention</CardTitle><p className="text-xs text-slate-500">Most overdue complaints, then lowest SLA · wards with {MIN_VOLUME}+ complaints</p></div>
            <Link to="/app/wards" className="whitespace-nowrap text-sm font-medium text-brand-700 hover:underline">All 50 wards →</Link>
          </CardHeader>
          <CardContent className="px-0">
            {!wm.data ? <div className="px-5"><Skeleton className="h-56" /></div> : <ul className="divide-y divide-slate-100">{attention.map((r) => <WardRow key={r.ward_id} r={r} metric="attention" />)}</ul>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div><CardTitle>Best-performing wards</CardTitle><p className="text-xs text-slate-500">Highest share resolved within SLA · wards with {MIN_VOLUME}+ complaints</p></div>
            <Link to="/app/wards" className="whitespace-nowrap text-sm font-medium text-brand-700 hover:underline">Ward matrix →</Link>
          </CardHeader>
          <CardContent className="px-0">
            {!wm.data ? <div className="px-5"><Skeleton className="h-56" /></div> : <ul className="divide-y divide-slate-100">{best.map((r) => <WardRow key={r.ward_id} r={r} metric="best" />)}</ul>}
          </CardContent>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <ChartCard className="xl:col-span-3" title="Is the city keeping up?" description="Complaints received vs resolved per day" rows={d?.trend ?? []}
          columns={[{ key: "bucket", label: "Date" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}
          actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
          {d ? <TrendChart data={d.trend} series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]}
            xFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <Card className="xl:col-span-2">
          <CardHeader><div><CardTitle>Department scorecard</CardTitle><p className="text-xs text-slate-500">Sorted by overdue backlog</p></div></CardHeader>
          <CardContent className="px-0">
            {!d ? <div className="px-5"><Skeleton className="h-56" /></div> : (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-[11px] uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-1.5 font-semibold">Department</th><th className="px-2 py-1.5 font-semibold">Overdue</th><th className="px-2 py-1.5 text-right font-semibold">Resolved</th><th className="px-5 py-1.5 text-right font-semibold">Avg time</th>
                </tr></thead>
                <tbody>
                  {depts.map((x) => (
                    <tr key={x.department_id} className="border-t border-slate-100">
                      <td className="max-w-40 truncate px-5 py-2 text-navy-800" title={x.department_name}>{x.department_name}</td>
                      <td className="w-32 px-2 py-2"><div className="flex items-center gap-2"><span className="tnum w-6 text-right text-xs font-semibold">{x.overdue}</span><Meter value={x.overdue} max={maxOverdue} tone="critical" /></div></td>
                      <td className="tnum px-2 py-2 text-right">{x.resolved}</td>
                      <td className="tnum whitespace-nowrap px-5 py-2 text-right text-slate-600">{hoursLabel(x.avg_resolution_hours)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader><CardTitle>Open complaints across Bathinda</CardTitle><span className="text-xs text-slate-500">{pts.data ? `${pts.data.items.length} with location` : ""}</span></CardHeader>
          <CardContent>
            <MapView points={points} height={330} />
            <div className="mt-2 text-xs text-slate-600"><Legend items={[{ label: "Overdue", color: "#dc3c3d" }, { label: "Awaiting review", color: "#f2a600" }, { label: "In progress", color: "#2456d6" }]} /></div>
          </CardContent>
        </Card>
        <div className="space-y-5 xl:col-span-2">
          {can("projects:read") && (
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2"><Building2 className="size-4 text-brand-600" /><CardTitle>Development works</CardTitle>{pj.data?.provenance.includes_demo_data && <DemoTag />}</div>
                <Link to="/app/projects" className="text-sm font-medium text-brand-700 hover:underline">Projects →</Link>
              </CardHeader>
              <CardContent>
                {!pj.data ? <Skeleton className="h-32" /> : (
                  <>
                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-lg bg-slate-50 py-2"><p className="tnum text-xl font-semibold">{live.length}</p><p className="text-[11px] text-slate-500">In progress</p></div>
                      <div className="rounded-lg bg-red-50 py-2"><p className="tnum text-xl font-semibold text-red-700">{pj.data.totals.delayed}</p><p className="text-[11px] text-red-700/80">Delayed</p></div>
                      <div className="rounded-lg bg-emerald-50 py-2"><p className="tnum text-xl font-semibold text-good-text">{pj.data.totals.completed}</p><p className="text-[11px] text-good-text/80">Completed</p></div>
                    </div>
                    <div className="mt-3 text-xs text-slate-500">Budget used: <span className="font-medium text-navy-800">{fmtINR(pj.data.totals.spent)}</span> of {fmtINR(pj.data.totals.budget)}{utilisation != null && ` (${utilisation}%)`}</div>
                    <div className="mt-1.5"><Meter value={utilisation} tone="brand" /></div>
                    <p className="mt-2 text-[11px] text-slate-400">Fictional demo projects — not real expenditure.</p>
                  </>
                )}
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeader><CardTitle>Latest updates</CardTitle><span className="text-xs text-slate-500">Live from the field</span></CardHeader>
            <CardContent>
              {!d ? <Skeleton className="h-40" /> : d.activity.length === 0 ? <p className="text-sm text-slate-500">No recent activity.</p> : (
                <ul className="space-y-2.5">
                  {d.activity.slice(0, 6).map((a, i) => (
                    <li key={i} className="flex items-start gap-2.5 text-sm">
                      <StatusBadge status={a.to_status} />
                      <Link to={`/app/complaints/${a.complaint_id}`} className="min-w-0 flex-1 hover:underline"><div className="truncate">{a.title}</div><div className="text-xs text-slate-500">{a.reference_no} · {relTime(a.at)}</div></Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          {can("ai:assistant") && (
            <Card className="border-brand-200 bg-gradient-to-br from-brand-50 to-white">
              <CardHeader><div className="flex items-center gap-2"><Sparkles className="size-4 text-brand-600" /><CardTitle>Ask Bathinda 360</CardTitle></div><Badge tone="slate">Read-only analytics</Badge></CardHeader>
              <CardContent>
                <ul className="space-y-1.5">
                  {ASK.map((q) => (
                    <li key={q}>
                      <Link to={`/app/assistant?q=${encodeURIComponent(q)}`} className="flex items-center gap-2 rounded-lg border border-brand-100 bg-white px-3 py-2 text-sm text-navy-800 transition hover:border-brand-300">
                        <Bot className="size-4 shrink-0 text-brand-600" /><span className="flex-1">{q}</span><ArrowRight className="size-3.5 text-slate-400" />
                      </Link>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
