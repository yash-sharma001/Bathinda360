import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Clock, Download, FileText, Gauge, Inbox, MessageSquareText, Star, Timer } from "lucide-react";
import { ActionCard, Hero, greeting, todayLabel } from "@/components/dashboard";
import { ChartCard, GroupedBars, Legend, SERIES, StatTile, TrendChart } from "@/components/charts";
import { MapView, type MapPoint } from "@/components/MapView";
import { DemoTag, Delta, PriorityBadge, ProvenanceBar, StatusBadge } from "@/components/domain";
import { Button, Card, CardContent, CardHeader, CardTitle, ErrorState, Select, Skeleton } from "@/components/ui";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Overview, Status } from "@/lib/types";
import { fmtNumber, hoursLabel, relTime } from "@/lib/utils";

const PERIODS = [
  { v: "7d", l: "Last 7 days" },
  { v: "30d", l: "Last 30 days" },
  { v: "90d", l: "Last 90 days" },
  { v: "this_month", l: "This month" },
  { v: "last_month", l: "Last month" },
];

export type GisPoint = { id: string; reference_no: string; title: string; status: Status; priority: string; category_code: string | null; category: string | null; lat: number; lng: number; ward: number | null; overdue: boolean; created_at: string; is_demo: boolean };
const STATUS_COLOR = (p: GisPoint) => (p.overdue ? "#dc3c3d" : p.status === "SUBMITTED" ? "#f2a600" : "#2456d6");

export default function CommandCentre() {
  const { user, can } = useAuth();
  const nav = useNavigate();
  const [period, setPeriod] = useState("30d");
  const q = useQuery({ queryKey: ["overview", period], queryFn: () => api<Overview>("/analytics/overview", { query: { period } }), refetchInterval: 60_000 });
  const pts = useQuery({ queryKey: ["gis-complaints", "open"], queryFn: () => api<{ items: GisPoint[] }>("/gis/complaints", { query: { status: ["OPEN"], period: "all" } }), enabled: can("gis:read") });
  const d = q.data;
  const points: MapPoint[] = useMemo(() => (pts.data?.items ?? []).map((p) => ({
    id: p.id, lat: p.lat, lng: p.lng, color: STATUS_COLOR(p), title: `${p.reference_no} · ${p.title}`, onClick: () => nav(`/app/complaints/${p.id}`),
  })), [pts.data, nav]);
  const scoped = !can("complaint:read_all");

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const k = d?.kpis, pk = d?.previous_kpis;
  const wards = d?.by_ward.map((w) => ({ ...w, label: `W${w.ward_number}` })) ?? [];
  const depts = d?.by_department.map((x) => ({ ...x, label: x.department_name })) ?? [];

  return (
    <div>
      <Hero variant="commissioner">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-300">{scoped && user?.department ? user.department.name : "Operations command · city-wide"}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-[28px]">{user?.role.code === "COMMISSIONER" ? "Operations Command Centre" : "Command Centre"}</h1>
            <p className="mt-1 text-sm text-navy-200">{greeting()}{user ? `, ${user.full_name.replace(" (Demo)", "")}` : ""} · {todayLabel()} · computed live from complaint records</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-40 border-white/15 bg-white/10 text-white [&>option]:text-navy-900" aria-label="Reporting period">
              {PERIODS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
            </Select>
            {can("reports:export") && <Button variant="outline" className="border-white/20 bg-transparent text-white hover:bg-white/10" onClick={() => download("/analytics/report.csv", { period }, `bathinda360-report-${period}.csv`)}><Download />Report (CSV)</Button>}
            <Button asChild className="bg-white text-navy-900 hover:bg-brand-50"><Link to={`/app/reports?period=${period}`}><FileText />Report (PDF)</Link></Button>
          </div>
        </div>
        {k && (
          <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <ActionCard to="/app/complaints?view=review" icon={MessageSquareText} label="Awaiting triage" value={fmtNumber(k.pending_review)} hint="Citizen complaints not yet reviewed" tone="brand" />
            <ActionCard to="/app/complaints?view=approval" icon={CheckCircle2} label="Awaiting confirmation" value={fmtNumber(k.pending_approval)} hint="Work done; citizen or councillor to confirm" tone="accent" />
            <ActionCard to="/app/complaints?view=overdue" icon={AlertTriangle} label="SLA breached" value={fmtNumber(k.overdue_now)} hint={`${k.critical_open} critical open`} tone="critical" />
            <ActionCard to="/app/wards" icon={Gauge} label="Wards below target" value={wards.filter((w) => w.overdue > 0).length} hint="Wards with overdue complaints" tone="warning" />
          </div>
        )}
      </Hero>
      <ProvenanceBar p={d?.provenance} period={d?.period} />

      <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4 xl:grid-cols-8">
        {!k || !pk ? Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-28" />) : (
          <>
            <StatTile label="Received" value={fmtNumber(k.received)} icon={Inbox} sub={<Delta current={k.received} previous={pk.received} invert />} hint="Complaints filed in the period" />
            <StatTile label="Resolved" value={fmtNumber(k.resolved)} icon={CheckCircle2} tone="good" sub={<Delta current={k.resolved} previous={pk.resolved} />} hint="Resolved or closed in the period" />
            <StatTile label="Open now" value={fmtNumber(k.open_now)} icon={Clock} tone="slate" hint="All unresolved complaints, regardless of period" />
            <StatTile label="Overdue now" value={fmtNumber(k.overdue_now)} icon={AlertTriangle} tone="critical" sub={k.critical_open ? `${k.critical_open} critical open` : undefined} hint="Open past SLA due time" />
            <StatTile label="SLA compliance" value={k.sla_compliance_pct == null ? "—" : `${k.sla_compliance_pct}%`} icon={Gauge} tone="info" sub={<Delta current={k.sla_compliance_pct} previous={pk.sla_compliance_pct} suffix=" pts" />} hint="Resolved within SLA ÷ resolved" />
            <StatTile label="Avg resolution" value={hoursLabel(k.avg_resolution_hours)} icon={Timer} tone="accent" sub={<Delta current={k.avg_resolution_hours} previous={pk.avg_resolution_hours} invert />} hint="Filing to resolution" />
            <StatTile label="Citizen rating" value={k.avg_rating == null ? "—" : `${k.avg_rating.toFixed(1)} / 5`} icon={Star} tone="warning" sub={`${k.feedback_count} ratings`} />
            <StatTile label="Awaiting action" value={fmtNumber(k.pending_review + k.pending_approval)} icon={MessageSquareText} tone="slate" sub={`${k.pending_review} review · ${k.pending_approval} approval`} />
          </>
        )}
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <ChartCard className="xl:col-span-3" title="Received vs resolved" description="Daily counts in the selected period" rows={d?.trend ?? []}
          columns={[{ key: "bucket", label: "Date" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}
          actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
          {d ? <TrendChart data={d.trend} series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]}
            xFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Open complaints map</CardTitle><span className="text-xs text-slate-500">{pts.data ? `${pts.data.items.length} open with location` : ""}</span></CardHeader>
          <CardContent>
            {can("gis:read") ? <MapView points={points} height={260} /> : <p className="text-sm text-slate-500">Map access is not enabled for your role.</p>}
            <div className="mt-2 flex gap-4 text-xs text-slate-600">
              <Legend items={[{ label: "Overdue", color: "#dc3c3d" }, { label: "Awaiting review", color: "#f2a600" }, { label: "In progress", color: "#2456d6" }]} />
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <ChartCard title="Ward performance" description="Received and open by ward — click a bar to open that ward’s dashboard" rows={d?.by_ward ?? []} height={280}
          columns={[{ key: "ward_name", label: "Ward", render: (r) => `${r.ward_number}. ${r.ward_name}` }, { key: "received", label: "Received", align: "right" }, { key: "open", label: "Open", align: "right" }, { key: "overdue", label: "Overdue", align: "right" }, { key: "avg_resolution_hours", label: "Avg resolution", align: "right", render: (r) => hoursLabel(r.avg_resolution_hours) }]}
          actions={<div className="flex flex-wrap items-center justify-end gap-3"><Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Open", color: SERIES[2] }]} />{can("complaint:read_all") && <Link to="/app/wards" className="text-sm font-medium text-brand-700 hover:underline">Full ward matrix →</Link>}</div>}>
          {d ? <GroupedBars data={wards} categoryKey="label" series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "open", label: "Open", color: SERIES[2] }]}
            onSelect={(r) => nav(can("complaint:read_all") ? `/app/wards/${r.ward_id}` : `/app/complaints?view=all&ward=${r.ward_id}`)} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <ChartCard title="Department performance" description="Received and resolved by department" rows={d?.by_department ?? []} height={280}
          columns={[{ key: "department_name", label: "Department" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }, { key: "overdue", label: "Overdue now", align: "right" }, { key: "avg_resolution_hours", label: "Avg resolution", align: "right", render: (r) => hoursLabel(r.avg_resolution_hours) }]}
          actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
          {d ? <GroupedBars data={depts} categoryKey="label" layout="horizontal" series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]}
            onSelect={(r) => can("complaint:read_all") && nav(`/app/complaints?view=all&dept=${r.department_id}`)} /> : <Skeleton className="h-full" />}
        </ChartCard>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader><CardTitle>Most overdue</CardTitle><Link to="/app/complaints?view=overdue" className="text-sm font-medium text-brand-700 hover:underline">View all</Link></CardHeader>
          <CardContent className="px-0">
            {!d ? <div className="px-5"><Skeleton className="h-40" /></div> : d.overdue.length === 0 ? <p className="px-5 text-sm text-slate-500">No overdue complaints. 🎉</p> : (
              <ul className="divide-y divide-slate-100">
                {d.overdue.map((o) => (
                  <li key={o.complaint_id}>
                    <Link to={`/app/complaints/${o.complaint_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 text-sm font-medium"><span className="truncate">{o.title}</span>{o.is_demo && <DemoTag />}</div>
                        <div className="text-xs text-slate-500">{o.reference_no} · {o.department ?? "—"} · {o.ward ?? "—"}</div>
                      </div>
                      <PriorityBadge priority={o.priority} />
                      <span className="tnum w-24 text-right text-xs font-semibold text-red-700">{hoursLabel(o.hours_overdue)} over</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Recent activity</CardTitle></CardHeader>
          <CardContent>
            {!d ? <Skeleton className="h-40" /> : (
              <ul className="space-y-3">
                {d.activity.map((a, i) => (
                  <li key={i} className="flex items-start gap-3 text-sm">
                    <StatusBadge status={a.to_status} />
                    <Link to={`/app/complaints/${a.complaint_id}`} className="min-w-0 flex-1 hover:underline"><div className="truncate">{a.title}</div><div className="text-xs text-slate-500">{a.reference_no} · by {a.actor_role.replace(/_/g, " ").toLowerCase()}</div></Link>
                    <span className="whitespace-nowrap text-xs text-slate-400">{relTime(a.at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {d && d.by_category.length > 0 && (
        <ChartCard className="mt-5" title="Top complaint categories" description="Received in period" rows={d.by_category} height={Math.max(200, d.by_category.length * 30)}
          columns={[{ key: "category_name", label: "Category" }, { key: "received", label: "Received", align: "right" }, { key: "open", label: "Open", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}>
          <GroupedBars data={d.by_category} categoryKey="category_name" layout="horizontal" series={[{ key: "received", label: "Received", color: SERIES[0] }]} />
        </ChartCard>
      )}
    </div>
  );
}
