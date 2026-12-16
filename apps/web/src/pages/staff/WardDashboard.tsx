import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, ArrowLeft, CheckCircle2, ClipboardList, Clock, Gauge, Inbox, Info, Star, Timer } from "lucide-react";
import { ChartCard, GroupedBars, Legend, SERIES, StatTile, TrendChart } from "@/components/charts";
import { MapView, type MapPoint } from "@/components/MapView";
import { Delta, DemoTag, PriorityBadge, ProvenanceBar, StatusBadge } from "@/components/domain";
import { Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, ErrorState, Select, Skeleton, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui";
import { Hero, HeroStat } from "@/components/dashboard";
import { ConfirmationInbox } from "@/components/workflow";
import { ProposalDialog } from "@/components/projects";
import { InfrastructureTab, ProjectsTab, SanitationTab, type WardServicesData } from "./WardServices";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Rank, WardScorecard } from "@/lib/types";
import type { GisPoint } from "./CommandCentre";
import { fmtNumber, hoursLabel, relTime } from "@/lib/utils";

const PERIODS = [
  { v: "7d", l: "Last 7 days" },
  { v: "30d", l: "Last 30 days" },
  { v: "90d", l: "Last 90 days" },
  { v: "this_month", l: "This month" },
  { v: "last_month", l: "Last month" },
  { v: "this_year", l: "This year" },
];

const PIN = (p: GisPoint) => (p.overdue ? "#dc3c3d" : p.status === "SUBMITTED" ? "#f2a600" : "#2456d6");

function RankLine({ r, city, label }: { r: Rank; city: string; label: string }) {
  return (
    <div className="space-y-0.5 text-xs text-slate-500">
      <div>City: <span className="tnum font-medium text-navy-800">{city}</span></div>
      {r.rank != null && <div title={`${label}: 1 = best of ${r.of} wards`}>Rank <span className="tnum font-medium text-navy-800">{r.rank}</span> of {r.of}</div>}
    </div>
  );
}

export default function WardDashboard() {
  const { id = "" } = useParams();
  const { user, can } = useAuth();
  const nav = useNavigate();
  const [period, setPeriod] = useState("30d");
  const [tab, setTab] = useState("overview");
  const svc = useQuery({ queryKey: ["ward-services", id], queryFn: () => api<WardServicesData>(`/wards/${id}/services`) });
  const q = useQuery({ queryKey: ["ward-scorecard", id, period], queryFn: () => api<WardScorecard>(`/analytics/wards/${id}/scorecard`, { query: { period } }), refetchInterval: 60_000 });
  const pts = useQuery({
    queryKey: ["gis-complaints", "ward", id],
    queryFn: () => api<{ items: GisPoint[] }>("/gis/complaints", { query: { status: ["OPEN"], period: "all", ward_id: id } }),
    enabled: can("gis:read"),
  });
  const points: MapPoint[] = useMemo(() => (pts.data?.items ?? []).map((p) => ({
    id: p.id, lat: p.lat, lng: p.lng, color: PIN(p), title: `${p.reference_no} · ${p.title}`, onClick: () => nav(`/app/complaints/${p.id}`),
  })), [pts.data, nav]);

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;
  const k = d?.kpis, pk = d?.previous_kpis, ck = d?.city_kpis;
  const isCouncillor = user?.role.code === "COUNCILLOR";
  const isOwnWard = user?.ward?.id === id;
  const wardFill = d ? (n: number) => (n === d.ward.number ? "#fdab74" : undefined) : undefined;
  const complaintsLink = `/app/complaints?view=open${isCouncillor ? "" : `&ward=${id}`}`;

  return (
    <div>
      <Hero variant="councillor">
        {can("complaint:read_all") && (
          <Link to="/app/wards" className="mb-3 inline-flex items-center gap-1 text-sm text-brand-100 hover:text-white"><ArrowLeft className="size-4" />Ward performance matrix</Link>
        )}
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex items-center gap-4">
            <span className="flex size-16 shrink-0 flex-col items-center justify-center rounded-2xl bg-white text-navy-950 shadow-lg">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-brand-700">Ward</span>
              <span className="tnum text-2xl font-bold leading-none">{d?.ward.number ?? "…"}</span>
            </span>
            <div>
              <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-brand-200">{isOwnWard ? "My ward" : "Ward dashboard"}{d?.ward.zone ? ` · ${d.ward.zone}` : ""}{d?.ward.is_demo && <DemoTag className="bg-white/90" />}</p>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-[30px]">{d ? d.ward.name : "Loading ward…"}</h1>
              <p className="mt-0.5 text-sm text-brand-100">{d ? (d.ward.councillor ? `Ward Councillor: ${d.ward.councillor}` : "No councillor account on record") : ""}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-40 border-white/20 bg-white/10 text-white [&>option]:text-navy-900" aria-label="Reporting period">
              {PERIODS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
            </Select>
            <Button className="bg-white text-navy-900 hover:bg-brand-50" onClick={() => nav(complaintsLink)}><ClipboardList />Ward complaints</Button>
          </div>
        </div>
        {k && (
          <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <HeroStat label="Open complaints" value={fmtNumber(k.open_now)} sub={`${k.critical_open} critical`} />
            <HeroStat label="Overdue" value={fmtNumber(k.overdue_now)} tone={k.overdue_now ? "bad" : "good"} />
            <HeroStat label="Garbage runs completed" value={svc.data?.sanitation.collection.coverage_pct == null ? "—" : `${svc.data.sanitation.collection.coverage_pct}%`} sub="Last 14 days" />
            <HeroStat label="Open road & drain defects" value={svc.data ? svc.data.infrastructure.open_issues : "…"} />
            <HeroStat label="Works in progress" value={svc.data ? svc.data.projects.totals.in_progress : "…"} sub={svc.data?.projects.totals.delayed ? `${svc.data.projects.totals.delayed} delayed` : undefined} />
          </div>
        )}
      </Hero>

      {isCouncillor && (
        <Callout icon={Info} className="mb-4" title="Everything in your ward, in one place">
          Complaints, garbage collection, roads and drains, and development works — limited to Ward {user?.ward?.number}. Complaints are assigned to field officers automatically. When an officer marks work done, you or the citizen confirm it — it is not closed until one of you does. You can add remarks on any complaint. Citizens’ contact details are not shown.
        </Callout>
      )}
      {isCouncillor && isOwnWard && <ConfirmationInbox />}
      {isCouncillor && isOwnWard && <WardReportButton />}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="mb-4">
          <TabsTrigger value="overview">Complaints overview</TabsTrigger>
          <TabsTrigger value="sanitation">Sanitation</TabsTrigger>
          <TabsTrigger value="infrastructure">Roads, drains & lights</TabsTrigger>
          <TabsTrigger value="projects">Development works</TabsTrigger>
        </TabsList>
        <TabsContent value="sanitation"><SanitationTab d={svc.data} /></TabsContent>
        <TabsContent value="infrastructure"><InfrastructureTab d={svc.data} /></TabsContent>
        <TabsContent value="projects">
          {isCouncillor && isOwnWard && can("projects:propose") && (
            <Callout icon={Info} className="mb-4" title="Propose new works for your ward">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span>Send a project with its cost and timeline to the Mayor. Once approved and funded, you record progress and spending, and the Mayor follows it live.</span>
                <span className="flex gap-2"><Button variant="outline" onClick={() => nav("/app/projects?approval=PENDING")}>My proposals</Button><ProposalDialog /></span>
              </div>
            </Callout>
          )}
          <ProjectsTab d={svc.data} />
        </TabsContent>
        <TabsContent value="overview">
      <ProvenanceBar p={d?.provenance} period={d?.period} />

      <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        {!k || !pk || !ck || !d ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-32" />) : (
          <>
            <StatTile label="Received" value={fmtNumber(k.received)} icon={Inbox} sub={<><Delta current={k.received} previous={pk.received} invert /><RankLine r={d.ranks.received} city={`${fmtNumber(ck.received)} total`} label="Volume (1 = most)" /></>} />
            <StatTile label="Resolved" value={fmtNumber(k.resolved)} icon={CheckCircle2} tone="good" sub={<Delta current={k.resolved} previous={pk.resolved} />} />
            <StatTile label="SLA compliance" value={k.sla_compliance_pct == null ? "—" : `${k.sla_compliance_pct}%`} icon={Gauge}
              sub={<RankLine r={d.ranks.sla_compliance_pct} city={ck.sla_compliance_pct == null ? "—" : `${ck.sla_compliance_pct}%`} label="SLA compliance" />} />
            <StatTile label="Avg resolution" value={hoursLabel(k.avg_resolution_hours)} icon={Timer} tone="accent"
              sub={<RankLine r={d.ranks.avg_resolution_hours} city={hoursLabel(ck.avg_resolution_hours)} label="Resolution time" />} />
            <StatTile label="Overdue now" value={fmtNumber(k.overdue_now)} icon={AlertTriangle} tone="critical"
              sub={<><div className="text-xs text-slate-500">{fmtNumber(k.open_now)} open · {k.critical_open} critical</div><RankLine r={d.ranks.overdue_now} city={`${(ck.overdue_now / Math.max(1, d.ward_count)).toFixed(1)} avg/ward`} label="Overdue backlog (1 = fewest)" /></>} />
            <StatTile label="Citizen rating" value={k.avg_rating == null ? "—" : `${k.avg_rating.toFixed(1)} / 5`} icon={Star} tone="warning"
              sub={<div className="text-xs text-slate-500">{k.feedback_count} ratings · City {ck.avg_rating == null ? "—" : ck.avg_rating.toFixed(1)}</div>} />
          </>
        )}
      </div>
      <p className="mt-2 text-xs text-slate-500">Ranks compare this ward with all {d?.ward_count ?? "—"} wards for the same period; 1 is best (for “Received”, 1 is the busiest ward).</p>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <ChartCard className="xl:col-span-3" title="Received vs resolved in this ward" description="Daily counts in the selected period" rows={d?.trend ?? []}
          columns={[{ key: "bucket", label: "Date" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}
          actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
          {d ? <TrendChart data={d.trend} series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]}
            xFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Open complaints in the ward</CardTitle><span className="text-xs text-slate-500">{pts.data ? `${pts.data.items.length} with location` : ""}</span></CardHeader>
          <CardContent>
            {can("gis:read") ? <MapView points={points} height={260} wardFill={wardFill} focusWard={d?.ward.number} /> : <p className="text-sm text-slate-500">Map access is not enabled for your role.</p>}
            <div className="mt-2 text-xs text-slate-600">
              <Legend items={[{ label: "Overdue", color: "#dc3c3d" }, { label: "Awaiting review", color: "#f2a600" }, { label: "In progress", color: "#2456d6" }]} />
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <ChartCard title="What residents report" description="Complaints received in the period, by category" rows={d?.by_category ?? []} height={Math.max(220, (d?.by_category.length ?? 0) * 30)}
          columns={[{ key: "category_name", label: "Category" }, { key: "received", label: "Received", align: "right" }, { key: "open", label: "Open", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}>
          {!d ? <Skeleton className="h-full" /> : d.by_category.length === 0 ? <p className="text-sm text-slate-500">No complaints in this period.</p>
            : <GroupedBars data={d.by_category} categoryKey="category_name" layout="horizontal" series={[{ key: "received", label: "Received", color: SERIES[0] }]} />}
        </ChartCard>
        <Card>
          <CardHeader><CardTitle>Departments serving this ward</CardTitle></CardHeader>
          <CardContent className="px-0">
            {!d ? <div className="px-5"><Skeleton className="h-40" /></div> : d.by_department.length === 0 ? <p className="px-5 text-sm text-slate-500">No complaints in this period.</p> : (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-2 font-semibold">Department</th><th className="px-3 py-2 text-right font-semibold">Received</th><th className="px-3 py-2 text-right font-semibold">Resolved</th><th className="px-3 py-2 text-right font-semibold">Overdue now</th><th className="px-5 py-2 text-right font-semibold">Avg time</th>
                </tr></thead>
                <tbody>
                  {d.by_department.map((x) => (
                    <tr key={x.department_id} className="border-t border-slate-100">
                      <td className="px-5 py-2.5 text-navy-800">{x.department_name}</td>
                      <td className="tnum px-3 py-2.5 text-right">{x.received}</td>
                      <td className="tnum px-3 py-2.5 text-right">{x.resolved}</td>
                      <td className="tnum px-3 py-2.5 text-right">{x.overdue > 0 ? <Badge tone="critical">{x.overdue}</Badge> : 0}</td>
                      <td className="tnum whitespace-nowrap px-5 py-2.5 text-right">{hoursLabel(x.avg_resolution_hours)}</td>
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
          <CardHeader><CardTitle>Most overdue in this ward</CardTitle><Link to={`/app/complaints?view=overdue${isCouncillor ? "" : `&ward=${id}`}`} className="text-sm font-medium text-brand-700 hover:underline">View all</Link></CardHeader>
          <CardContent className="px-0">
            {!d ? <div className="px-5"><Skeleton className="h-40" /></div> : d.overdue.length === 0 ? <p className="px-5 text-sm text-slate-500">No overdue complaints in this ward.</p> : (
              <ul className="divide-y divide-slate-100">
                {d.overdue.map((o) => (
                  <li key={o.complaint_id}>
                    <Link to={`/app/complaints/${o.complaint_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 text-sm font-medium"><span className="truncate">{o.title}</span>{o.is_demo && <DemoTag />}</div>
                        <div className="text-xs text-slate-500">{o.reference_no} · {o.department ?? "—"} · {o.category ?? "Awaiting review"}</div>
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
          <CardHeader><CardTitle>Recent activity</CardTitle><Clock className="size-4 text-slate-400" /></CardHeader>
          <CardContent>
            {!d ? <Skeleton className="h-40" /> : d.activity.length === 0 ? <p className="text-sm text-slate-500">No recent activity.</p> : (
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
        </TabsContent>
      </Tabs>
    </div>
  );
}

/** Councillor: get last month's ward report on WhatsApp (it is also sent automatically on the 1st of each month). */
function WardReportButton() {
  const m = useMutation({
    mutationFn: () => api<{ month: string; sent: number; mode: string }>("/whatsapp/ward-reports/send", { method: "POST", body: {} }),
    onSuccess: (r) => toast.success(r.mode === "demo" ? `Report for ${r.month} created — demo mode, shown in the WhatsApp simulator only` : `Report for ${r.month} sent to your WhatsApp`),
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not send the report"),
  });
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm">
      <span className="text-emerald-900"><b>Monthly ward report on WhatsApp</b> — sent automatically on the 1st of every month.</span>
      <Button size="sm" variant="outline" loading={m.isPending} onClick={() => m.mutate()}>Send last month's report now</Button>
    </div>
  );
}
