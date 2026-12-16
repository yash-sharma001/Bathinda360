import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BadgeCheck, ClipboardList, Inbox, Sparkles, UserCheck, Users } from "lucide-react";
import { ChartCard, GroupedBars, Legend, SERIES, TrendChart } from "@/components/charts";
import { ActionCard, Hero, Meter, greeting, todayLabel } from "@/components/dashboard";
import { DemoTag, PriorityBadge, ProvenanceBar, StatusBadge } from "@/components/domain";
import { OfficerAvailability } from "@/components/workflow";
import { Badge, Card, CardContent, CardHeader, CardTitle, ErrorState, Select, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ComplaintListItem, Overview, Page } from "@/lib/types";
import { fmtNumber, hoursLabel, relTime } from "@/lib/utils";

type Workload = { items: { id: string; full_name: string; designation: string | null; is_demo: boolean; open: number; overdue: number; in_progress: number; pending_approval: number; resolved_30d: number }[] };

export default function DepartmentHome() {
  const { user } = useAuth();
  const [period, setPeriod] = useState("30d");
  const ov = useQuery({ queryKey: ["overview", "dept", period], queryFn: () => api<Overview>("/analytics/overview", { query: { period } }), refetchInterval: 60_000 });
  const team = useQuery({ queryKey: ["team-workload"], queryFn: () => api<Workload>("/analytics/team-workload"), refetchInterval: 60_000 });
  const d = ov.data, k = d?.kpis;
  const maxOpen = Math.max(1, ...(team.data?.items ?? []).map((o) => o.open));
  if (ov.error) return <ErrorState error={ov.error} onRetry={() => ov.refetch()} />;

  return (
    <div>
      <Hero variant="department">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-700">Department desk</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight text-navy-900 md:text-[28px]">{user?.department?.name ?? "Department"}</h1>
            <p className="mt-1 text-sm text-slate-600">{greeting()}, {user?.full_name.replace(" (Demo)", "")} · {todayLabel()}</p>
          </div>
          <div className="flex items-center gap-3">
            <div className="hidden text-right text-xs text-slate-500 md:block">
              <div>SLA in period <span className="tnum font-semibold text-navy-900">{k?.sla_compliance_pct == null ? "—" : `${k.sla_compliance_pct}%`}</span></div>
              <div>Avg fix time <span className="tnum font-semibold text-navy-900">{hoursLabel(k?.avg_resolution_hours)}</span></div>
            </div>
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-40" aria-label="Reporting period">
              <option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="90d">Last 90 days</option>
            </Select>
          </div>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {!k ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[88px]" />) : (
            <>
              <ActionCard to="/app/complaints?view=review" icon={Sparkles} label="Needs review" value={fmtNumber(k.pending_review)} hint="Confirm the suggested category & priority" tone="brand" />
              <ActionCard to="/app/complaints?view=approval" icon={BadgeCheck} label="Awaiting confirmation" value={fmtNumber(k.pending_approval)} hint="Work done; citizen or councillor to confirm. Check proof, send back if needed" tone="accent" />
              <ActionCard to="/app/complaints?view=overdue" icon={AlertTriangle} label="Overdue" value={fmtNumber(k.overdue_now)} hint={`${k.critical_open} critical open`} tone="critical" />
              <ActionCard to="/app/complaints?view=open" icon={Inbox} label="Open in department" value={fmtNumber(k.open_now)} hint="All unresolved complaints" tone="warning" />
            </>
          )}
        </div>
      </Hero>

      <ProvenanceBar p={d?.provenance} period={d?.period} />

      {user?.department && <div className="mt-5"><OfficerAvailability departmentId={user.department.id} canManage /></div>}

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader>
            <div className="flex items-center gap-2"><Users className="size-4 text-brand-600" /><CardTitle>My team</CardTitle></div>
            <span className="text-xs text-slate-500">Current workload · resolutions in the last 30 days</span>
          </CardHeader>
          <CardContent className="px-0">
            {!team.data ? <div className="px-5"><Skeleton className="h-48" /></div> : team.data.items.length === 0 ? <p className="px-5 text-sm text-slate-500">No field officers in this department.</p> : (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-[11px] uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-1.5 font-semibold">Officer</th><th className="px-2 py-1.5 font-semibold">Open load</th><th className="px-2 py-1.5 text-right font-semibold">In progress</th>
                  <th className="px-2 py-1.5 text-right font-semibold">To confirm</th><th className="px-2 py-1.5 text-right font-semibold">Overdue</th><th className="px-5 py-1.5 text-right font-semibold">Resolved 30d</th>
                </tr></thead>
                <tbody>
                  {team.data.items.map((o) => (
                    <tr key={o.id} className="border-t border-slate-100">
                      <td className="px-5 py-2.5"><div className="flex items-center gap-1.5 whitespace-nowrap font-medium text-navy-900">{o.full_name}{o.is_demo && <DemoTag />}</div></td>
                      <td className="w-40 px-2 py-2.5"><div className="flex items-center gap-2"><span className="tnum w-5 text-right font-semibold">{o.open}</span><Meter value={o.open} max={maxOpen} tone={o.overdue ? "critical" : "brand"} /></div></td>
                      <td className="tnum px-2 py-2.5 text-right">{o.in_progress}</td>
                      <td className="tnum px-2 py-2.5 text-right">{o.pending_approval ? <Badge tone="info">{o.pending_approval}</Badge> : 0}</td>
                      <td className="tnum px-2 py-2.5 text-right">{o.overdue ? <Badge tone="critical">{o.overdue}</Badge> : 0}</td>
                      <td className="tnum px-5 py-2.5 text-right font-medium">{o.resolved_30d}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Most overdue</CardTitle><Link to="/app/complaints?view=overdue" className="text-sm font-medium text-brand-700 hover:underline">Queue →</Link></CardHeader>
          <CardContent className="px-0">
            {!d ? <div className="px-5"><Skeleton className="h-48" /></div> : d.overdue.length === 0 ? <p className="px-5 text-sm text-slate-500">Nothing overdue. Well done.</p> : (
              <ul className="divide-y divide-slate-100">
                {d.overdue.slice(0, 7).map((o) => (
                  <li key={o.complaint_id}>
                    <Link to={`/app/complaints/${o.complaint_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
                      <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{o.title}</div><div className="text-xs text-slate-500">{o.reference_no} · {o.ward ?? "—"} · <span className={o.assignee ? "text-slate-700" : "text-amber-700"}>{o.assignee ?? "Unassigned"}</span></div></div>
                      <PriorityBadge priority={o.priority} />
                      <span className="tnum w-20 text-right text-xs font-semibold text-red-700">{hoursLabel(o.hours_overdue)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <DepartmentTickets />

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <ChartCard title="Received vs resolved" description="Your department, per day" rows={d?.trend ?? []}
          columns={[{ key: "bucket", label: "Date" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}
          actions={<div className="flex items-center gap-3"><Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} /></div>}>
          {d ? <TrendChart data={d.trend} series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]}
            xFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <ChartCard title="Where the work is" description="Open complaints by ward (top 12)" rows={d?.by_ward ?? []}
          columns={[{ key: "ward_name", label: "Ward", render: (r) => `${r.ward_number}. ${r.ward_name}` }, { key: "open", label: "Open", align: "right" }, { key: "overdue", label: "Overdue", align: "right" }]}
          actions={<Link to="/app/complaints?view=open" className="flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"><ClipboardList className="size-4" />Queue</Link>}>
          {d ? <GroupedBars data={[...d.by_ward].sort((a, b) => b.open - a.open).slice(0, 12).map((w) => ({ ...w, label: `W${w.ward_number}` }))} categoryKey="label" series={[{ key: "open", label: "Open", color: SERIES[0] }]} /> : <Skeleton className="h-full" />}
        </ChartCard>
      </div>
    </div>
  );
}

/** Latest open tickets in the department, each with the officer it is assigned to. */
function DepartmentTickets() {
  const q = useQuery({
    queryKey: ["complaints", "desk-tickets"],
    queryFn: () => api<Page<ComplaintListItem>>("/complaints", { query: { status: ["SUBMITTED", "ASSIGNED", "IN_PROGRESS", "PENDING_APPROVAL", "REOPENED"], sort: "-updated_at", page_size: 10 } }),
    refetchInterval: 60_000,
  });
  const items = q.data?.items ?? [];
  return (
    <Card className="mt-5" data-testid="desk-tickets">
      <CardHeader>
        <CardTitle>Department tickets</CardTitle>
        <Link to="/app/complaints?view=open" className="text-sm font-medium text-brand-700 hover:underline">All tickets →</Link>
      </CardHeader>
      <CardContent className="px-0">
        {q.isLoading ? <div className="px-5"><Skeleton className="h-48" /></div> : items.length === 0 ? <p className="px-5 text-sm text-slate-500">No open tickets.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-slate-100 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="px-5 py-2 font-medium">Ticket</th><th className="px-2 py-2 font-medium">Ward</th><th className="px-2 py-2 font-medium">Status</th>
                <th className="px-2 py-2 font-medium">Assigned officer</th><th className="px-5 py-2 text-right font-medium">Updated</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="max-w-80 px-5 py-2.5"><Link to={`/app/complaints/${c.id}`} className="block truncate font-medium text-navy-900 hover:underline">{c.title}</Link><div className="font-mono text-[11px] text-slate-400">{c.reference_no}</div></td>
                    <td className="px-2 py-2.5 text-xs">{c.ward ? `${c.ward.number}. ${c.ward.name}` : "—"}</td>
                    <td className="px-2 py-2.5"><StatusBadge status={c.status} /></td>
                    <td className="px-2 py-2.5">{c.current_assignee
                      ? <span className="flex items-center gap-1.5"><UserCheck className="size-4 text-brand-600" />{c.current_assignee.full_name}</span>
                      : <Badge tone="warning">Unassigned</Badge>}</td>
                    <td className="px-5 py-2.5 text-right text-xs text-slate-500">{relTime(c.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
