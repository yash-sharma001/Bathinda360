import { Link } from "react-router-dom";
import { AlertTriangle, Building2, CalendarDays, CheckCircle2, Construction, Recycle, Truck, Users } from "lucide-react";
import { ChartCard, GroupedBars, Legend, StatTile } from "@/components/charts";
import { Meter } from "@/components/dashboard";
import { MapView, type MapPoint } from "@/components/MapView";
import { DemoTag } from "@/components/domain";
import { Badge, Callout, Card, CardContent, CardHeader, CardTitle, EmptyState, Skeleton } from "@/components/ui";
import { cn, fmtDate, fmtINR, relTime } from "@/lib/utils";
import { HEALTH, type Project } from "./Projects";

export type WardServicesData = {
  ward: { id: string; number: number; name: string; is_demo: boolean };
  period_days: number;
  sanitation: {
    routes: { id: string; code: string; name: string; schedule_days: string[]; runs_today: boolean; shift_start: string | null; shift_end: string | null; stops: number; vehicle: string | null; last_log: { date: string; status: string } | null; is_demo: boolean }[];
    collection: { COMPLETED: number; PARTIAL: number; MISSED: number; runs: number; coverage_pct: number | null };
    trend: { date: string; COMPLETED: number; PARTIAL: number; MISSED: number }[];
    vehicles: { id: string; registration_no: string; vehicle_type: string; status: string; position: { lat: number; lng: number; state: string; simulated: boolean } | null; is_demo: boolean }[];
    attendance: { date: string | null; workers: number; PRESENT: number; LATE: number; LEAVE: number; ABSENT: number };
    missed_pickup_complaints_open: number;
  };
  infrastructure: {
    assets: { asset_type: string; GOOD: number; FAIR: number; POOR: number; CRITICAL: number; total: number }[];
    asset_total: number; poor_or_critical: number; open_issues: number; resolved_in_period: number;
    issues: { id: string; reference_no: string; issue_type: string; severity: string; status: string; description: string; latitude: number | null; longitude: number | null; created_at: string; asset: { name: string } | null; is_demo: boolean }[];
  };
  projects: { items: Project[]; totals: { count: number; budget: number; spent: number; delayed: number; in_progress: number } };
  provenance: { generated_at: string; includes_demo_data: boolean; notes: string[] };
};

const label = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
/* Collection outcome is an ordinal state → status colours with labels (never colour alone). */
const RUN = { COMPLETED: "#0aac23", PARTIAL: "#fbb315", MISSED: "#dc3c3d" } as const;
/* Asset condition: single-hue sequential ramp, good = lightest. */
const COND = [{ k: "GOOD", c: "#fed0aa" }, { k: "FAIR", c: "#fdab74" }, { k: "POOR", c: "#e0590b" }, { k: "CRITICAL", c: "#7f2f0f" }] as const;
const SEV: Record<string, "critical" | "serious" | "warning" | "slate"> = { CRITICAL: "critical", HIGH: "serious", MEDIUM: "warning", LOW: "slate" };

export function SanitationTab({ d }: { d?: WardServicesData }) {
  if (!d) return <Skeleton className="h-96" />;
  const s = d.sanitation;
  const att = s.attendance;
  const present = att.PRESENT + att.LATE;
  const vehiclePts: MapPoint[] = s.vehicles.filter((v) => v.position).map((v) => ({ id: v.id, lat: v.position!.lat, lng: v.position!.lng, color: "#0f1d3a", title: `${v.registration_no} · ${v.position!.state.toLowerCase().replace("_", " ")} (simulated)` }));
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatTile label={`Collection runs completed (${d.period_days}d)`} value={s.collection.coverage_pct == null ? "—" : `${s.collection.coverage_pct}%`} icon={Recycle} tone="good" sub={<span className="text-xs text-slate-500">{s.collection.COMPLETED} of {s.collection.runs} runs · {s.collection.MISSED} missed</span>} />
        <StatTile label="Workers present (latest roll-call)" value={att.workers ? `${present} / ${att.workers}` : "—"} icon={Users} sub={<span className="text-xs text-slate-500">{att.date ? `${fmtDate(att.date)} · ${att.ABSENT} absent · ${att.LEAVE} on leave` : "No attendance recorded"}</span>} />
        <StatTile label="Vehicles serving the ward" value={s.vehicles.length} icon={Truck} tone="slate" sub={<span className="text-xs text-slate-500">{s.vehicles.filter((v) => v.status === "ACTIVE").length} active</span>} />
        <StatTile label="Missed-pickup complaints open" value={s.missed_pickup_complaints_open} icon={AlertTriangle} tone={s.missed_pickup_complaints_open ? "critical" : "good"} sub={<Link to="/app/complaints?view=open" className="text-xs font-medium text-brand-700 hover:underline">See ward complaints</Link>} />
      </div>
      <div className="grid gap-5 xl:grid-cols-5">
        <ChartCard className="xl:col-span-3" title="Daily collection outcome" description={`Last ${d.period_days} days, all routes in the ward`} rows={s.trend}
          columns={[{ key: "date", label: "Date" }, { key: "COMPLETED", label: "Completed", align: "right" }, { key: "PARTIAL", label: "Partial", align: "right" }, { key: "MISSED", label: "Missed", align: "right" }]}
          actions={<Legend items={[{ label: "Completed", color: RUN.COMPLETED }, { label: "Partial", color: RUN.PARTIAL }, { label: "Missed", color: RUN.MISSED }]} />}>
          {s.trend.length ? <GroupedBars stacked data={s.trend.map((r) => ({ ...r, label: new Date(r.date).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) }))} categoryKey="label"
            series={[{ key: "COMPLETED", label: "Completed", color: RUN.COMPLETED }, { key: "PARTIAL", label: "Partial", color: RUN.PARTIAL }, { key: "MISSED", label: "Missed", color: RUN.MISSED }]} /> : <p className="text-sm text-slate-500">No collection logs in this period.</p>}
        </ChartCard>
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Collection vehicles</CardTitle><DemoTag /></CardHeader>
          <CardContent>
            <MapView points={vehiclePts} height={220} cluster={false} focusWard={d.ward.number} wardFill={(n) => (n === d.ward.number ? "#fdab74" : undefined)} />
            <p className="mt-2 text-[11px] text-slate-500">Positions are simulated along demo routes — no GPS devices are connected.</p>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader><div className="flex items-center gap-2"><CalendarDays className="size-4 text-brand-600" /><CardTitle>Ward collection schedule</CardTitle></div></CardHeader>
        <CardContent className="px-0">
          {s.routes.length === 0 ? <p className="px-5 text-sm text-slate-500">No routes registered for this ward.</p> : (
            <table className="w-full text-sm">
              <thead><tr className="text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-5 py-1.5 font-semibold">Route</th><th className="px-2 py-1.5 font-semibold">Days</th><th className="px-2 py-1.5 font-semibold">Shift</th><th className="px-2 py-1.5 font-semibold">Vehicle</th><th className="px-5 py-1.5 font-semibold">Last run</th>
              </tr></thead>
              <tbody>
                {s.routes.map((r) => (
                  <tr key={r.id} className="border-t border-slate-100">
                    <td className="px-5 py-2.5"><div className="font-medium text-navy-900">{r.name}</div><div className="text-xs text-slate-500">{r.code} · {r.stops} stops {r.runs_today && <Badge tone="info" className="ml-1 text-[10px]">Runs today</Badge>}</div></td>
                    <td className="px-2 py-2.5"><div className="flex flex-wrap gap-0.5">{["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"].map((day) => <span key={day} className={cn("rounded px-1 text-[10px] font-semibold", r.schedule_days.includes(day) ? "bg-brand-100 text-brand-800" : "text-slate-300")}>{day[0]}</span>)}</div></td>
                    <td className="tnum whitespace-nowrap px-2 py-2.5 text-slate-600">{r.shift_start?.slice(0, 5)}–{r.shift_end?.slice(0, 5)}</td>
                    <td className="px-2 py-2.5 text-slate-600">{r.vehicle ?? "—"}</td>
                    <td className="px-5 py-2.5">{r.last_log ? <span className="inline-flex items-center gap-1.5 text-xs"><span className="size-2 rounded-full" style={{ background: RUN[r.last_log.status as keyof typeof RUN] }} />{label(r.last_log.status)} · {fmtDate(r.last_log.date)}</span> : <span className="text-xs text-slate-400">No log</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function InfrastructureTab({ d }: { d?: WardServicesData }) {
  if (!d) return <Skeleton className="h-96" />;
  const inf = d.infrastructure;
  const pts: MapPoint[] = inf.issues.filter((i) => i.latitude != null).map((i) => ({ id: i.id, lat: i.latitude!, lng: i.longitude!, color: i.severity === "CRITICAL" || i.severity === "HIGH" ? "#dc3c3d" : "#f2a600", title: `${i.reference_no} · ${label(i.issue_type)}` }));
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatTile label="Registered assets" value={inf.asset_total} icon={Building2} tone="slate" sub={<span className="text-xs text-slate-500">Roads, lights, drains, pipelines…</span>} />
        <StatTile label="Assets in poor or critical condition" value={inf.poor_or_critical} icon={AlertTriangle} tone={inf.poor_or_critical ? "warning" : "good"} />
        <StatTile label="Open defects" value={inf.open_issues} icon={Construction} tone={inf.open_issues ? "critical" : "good"} />
        <StatTile label={`Defects fixed (${d.period_days}d)`} value={inf.resolved_in_period} icon={CheckCircle2} tone="good" />
      </div>
      <div className="grid gap-5 xl:grid-cols-5">
        <ChartCard className="xl:col-span-2" title="Asset condition" description="Count of assets by type and condition" rows={inf.assets}
          columns={[{ key: "asset_type", label: "Type", render: (r) => label(r.asset_type) }, ...COND.map((c) => ({ key: c.k, label: label(c.k), align: "right" as const }))]}
          actions={<Legend items={COND.map((c) => ({ label: label(c.k), color: c.c }))} />} height={Math.max(200, inf.assets.length * 34)}>
          {inf.assets.length ? <GroupedBars stacked layout="horizontal" data={inf.assets.map((a) => ({ ...a, label: label(a.asset_type) }))} categoryKey="label" series={COND.map((c) => ({ key: c.k, label: label(c.k), color: c.c }))} /> : <p className="text-sm text-slate-500">No assets registered for this ward.</p>}
        </ChartCard>
        <Card className="xl:col-span-3">
          <CardHeader><CardTitle>Open defects in the ward</CardTitle><span className="text-xs text-slate-500">Most severe first</span></CardHeader>
          <CardContent className="grid gap-4 px-0 lg:grid-cols-2">
            <div className="px-5 lg:pr-0"><MapView points={pts} height={260} cluster={false} focusWard={d.ward.number} wardFill={(n) => (n === d.ward.number ? "#fdab74" : undefined)} /></div>
            {inf.issues.length === 0 ? <EmptyState icon={CheckCircle2} title="No open defects" /> : (
              <ul className="max-h-[260px] divide-y divide-slate-100 overflow-y-auto pr-5 lg:pl-0">
                {inf.issues.map((i) => (
                  <li key={i.id} className="py-2">
                    <div className="flex items-center gap-2"><Badge tone={SEV[i.severity] ?? "slate"}>{label(i.severity)}</Badge><span className="truncate text-sm font-medium text-navy-900">{label(i.issue_type)}</span>{i.is_demo && <DemoTag />}</div>
                    <p className="mt-0.5 line-clamp-1 text-xs text-slate-500">{i.reference_no} · {i.asset?.name ?? i.description} · {label(i.status)} · {relTime(i.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function ProjectsTab({ d }: { d?: WardServicesData }) {
  if (!d) return <Skeleton className="h-96" />;
  const p = d.projects;
  return (
    <div className="space-y-5">
      <Callout tone="demo" title="Fictional development works">Projects, contractors and amounts below are DEMO records, not real municipal expenditure.</Callout>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatTile label="Works in this ward" value={p.totals.count} icon={Construction} tone="slate" />
        <StatTile label="In progress" value={p.totals.in_progress} icon={Construction} />
        <StatTile label="Delayed" value={p.totals.delayed} icon={AlertTriangle} tone={p.totals.delayed ? "critical" : "good"} />
        <StatTile label="Spent of sanctioned" value={fmtINR(p.totals.spent)} icon={Building2} tone="accent" sub={<span className="text-xs text-slate-500">of {fmtINR(p.totals.budget)}</span>} />
      </div>
      {p.items.length === 0 ? <Card><EmptyState icon={Construction} title="No works registered in this ward" /></Card> : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {p.items.map((x) => (
            <Link key={x.id} to={`/app/projects/${x.id}`} className="rounded-[var(--radius-card)] border border-slate-200 bg-white p-4 shadow-[var(--shadow-card)] transition hover:border-brand-300">
              <div className="flex items-start justify-between gap-2"><p className="font-medium text-navy-900">{x.name}</p><Badge tone={HEALTH[x.health]?.tone ?? "slate"}>{HEALTH[x.health]?.label ?? x.health}</Badge></div>
              <p className="mt-0.5 text-xs text-slate-500">{x.code} · {x.department?.name ?? "—"}</p>
              <div className="mt-3 flex items-center justify-between text-xs text-slate-500"><span>Progress</span><span className="tnum font-semibold text-navy-900">{x.progress_percent}%{x.expected_progress != null && <span className="font-normal text-slate-400"> / {x.expected_progress}% planned</span>}</span></div>
              <div className="mt-1"><Meter value={x.progress_percent} tone={x.health === "DELAYED" ? "critical" : "brand"} /></div>
              <p className="mt-2 text-xs text-slate-500">Due {fmtDate(x.planned_end_date)}{x.delay_days > 0 && <span className="font-medium text-red-700"> · {x.delay_days} days late</span>}</p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
