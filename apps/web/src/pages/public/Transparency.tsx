import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CheckCircle2, Clock, Inbox, ShieldCheck, Star, Timer } from "lucide-react";
import { ChartCard, GroupedBars, Legend, SERIES, StatTile, TrendChart } from "@/components/charts";
import { ProvenanceBar } from "@/components/domain";
import { Badge, Callout, Card, CardContent, CardHeader, CardTitle, ErrorState, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { Provenance } from "@/lib/types";
import { fmtDate, fmtINR, fmtNumber, hoursLabel } from "@/lib/utils";

type PublicOverview = {
  period: string;
  kpis: { received: number; resolved: number; open_now: number; overdue_now: number; avg_resolution_hours: number | null; sla_compliance_pct: number | null; avg_rating: number | null; feedback_count: number };
  trend: { bucket: string; received: number; resolved: number }[];
  trend_granularity: string;
  by_ward: { ward_number: number; ward_name: string; is_demo: boolean; received: number | null; resolved: number | null; open: number | null; avg_resolution_hours: number | null; suppressed: boolean }[];
  by_department: { department_name: string; received: number | null; resolved: number | null; open: number | null; overdue: number | null; avg_resolution_hours: number | null; suppressed: boolean }[];
  by_category: { category_name: string; received: number; resolved: number }[];
  suppression_threshold: number;
  provenance: Provenance;
};
type PublicProjects = { items: { code: string; name: string; department: string; ward: string; status: string; progress_percent: number; planned_end_date: string; actual_end_date: string | null; sanctioned_budget: number | null; latest_update: string | null; is_demo: boolean }[]; note: string };

export default function Transparency() {
  const { t } = useTranslation();
  const [period, setPeriod] = useState("30d");
  const q = useQuery({ queryKey: ["public", "overview", period], queryFn: () => api<PublicOverview>("/public/overview", { query: { period } }) });
  const projects = useQuery({ queryKey: ["public", "projects"], queryFn: () => api<PublicProjects>("/public/projects") });
  const d = q.data;
  const dayFmt = (v: string) => fmtDate(v).replace(/,? \d{4}$/, "");

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 md:px-6">
      <PageHeader
        eyebrow="Public Transparency Portal"
        title="City service performance"
        subtitle="Approved aggregate statistics. No personal information or internal records are published."
        actions={
          <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-44" aria-label="Period">
            {["7d", "30d", "90d", "this_month", "last_month", "this_year"].map((p) => <option key={p} value={p}>{t(`periods.${p}`)}</option>)}
          </Select>
        }
      />
      <Callout tone="demo" icon={ShieldCheck} className="mb-5">
        All figures on this page are computed live from the Bathinda 360 demo database and are <strong>fictional</strong>. They are not official statistics of the Municipal Corporation Bathinda.
        Groups with fewer than {d?.suppression_threshold ?? 3} complaints are hidden to protect privacy.
      </Callout>
      {q.error && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {!d && q.isLoading && <div className="grid gap-4 md:grid-cols-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)}</div>}
      {d && (
        <div className="space-y-5">
          <ProvenanceBar p={d.provenance} period={t(`periods.${d.period}`)} />
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile label="Complaints received" value={fmtNumber(d.kpis.received)} icon={Inbox} />
            <StatTile label="Resolved in period" value={fmtNumber(d.kpis.resolved)} icon={CheckCircle2} tone="good" />
            <StatTile label="Average resolution time" value={hoursLabel(d.kpis.avg_resolution_hours)} icon={Timer} tone="accent" />
            <StatTile label="Resolved within SLA" value={d.kpis.sla_compliance_pct != null ? `${fmtNumber(d.kpis.sla_compliance_pct, 1)}%` : "—"} icon={Clock} tone="slate"
              sub={<span className="inline-flex items-center gap-1 text-xs text-slate-500"><Star className="size-3 text-amber-500" />Citizen rating {d.kpis.avg_rating ?? "—"} / 5 ({d.kpis.feedback_count} responses)</span>} />
          </div>
          <ChartCard title="Complaints received vs resolved" description={`Per ${d.trend_granularity}, India Standard Time`} rows={d.trend}
            columns={[{ key: "bucket", label: "Period" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }]}
            actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
            <TrendChart data={d.trend} xFormatter={dayFmt} series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]} />
          </ChartCard>
          <div className="grid gap-5 lg:grid-cols-2">
            <ChartCard title="By department" rows={d.by_department} height={300}
              columns={[{ key: "department_name", label: "Department" }, { key: "received", label: "Received", align: "right" }, { key: "resolved", label: "Resolved", align: "right" }, { key: "avg_resolution_hours", label: "Avg. resolution", align: "right", render: (r) => r.suppressed ? "suppressed" : hoursLabel(r.avg_resolution_hours) }]}
              actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
              <GroupedBars layout="horizontal" data={d.by_department.filter((x) => !x.suppressed)} categoryKey="department_name" series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]} />
            </ChartCard>
            <ChartCard title="By ward" description="DEMO ward grid — not official ward boundaries" rows={d.by_ward} height={300}
              columns={[{ key: "ward_number", label: "Ward", render: (r) => `${r.ward_number}. ${r.ward_name}` }, { key: "received", label: "Received", align: "right", render: (r) => r.suppressed ? "suppressed" : fmtNumber(r.received) }, { key: "resolved", label: "Resolved", align: "right", render: (r) => r.suppressed ? "—" : fmtNumber(r.resolved) }]}
              actions={<Legend items={[{ label: "Received", color: SERIES[0] }, { label: "Resolved", color: SERIES[1] }]} />}>
              <GroupedBars data={d.by_ward.filter((x) => !x.suppressed).map((w) => ({ ...w, label: `W${w.ward_number}` }))} categoryKey="label" series={[{ key: "received", label: "Received", color: SERIES[0] }, { key: "resolved", label: "Resolved", color: SERIES[1] }]} />
            </ChartCard>
          </div>
          <Card>
            <CardHeader>
              <div><CardTitle>Municipal projects — public updates</CardTitle><p className="mt-0.5 text-[13px] text-slate-500">{projects.data?.note}</p></div>
            </CardHeader>
            <CardContent className="px-0">
              <Table>
                <thead><tr><Th>Project</Th><Th>Department</Th><Th>Status</Th><Th className="text-right">Progress</Th><Th>Planned completion</Th><Th className="text-right">Sanctioned</Th></tr></thead>
                <tbody>
                  {projects.data?.items.map((p) => (
                    <tr key={p.code}>
                      <Td><div className="font-medium">{p.name}</div><div className="text-xs text-slate-500">{p.ward}</div></Td>
                      <Td>{p.department}</Td>
                      <Td><Badge tone={p.status === "COMPLETED" ? "good" : p.status === "ON_HOLD" ? "warning" : "info"}>{p.status.replace("_", " ").toLowerCase()}</Badge> {p.is_demo && <Badge tone="demo" className="ml-1 text-[10px]">DEMO</Badge>}</Td>
                      <Td className="text-right"><div className="ml-auto flex w-28 items-center gap-2"><div className="h-1.5 flex-1 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-600" style={{ width: `${p.progress_percent}%` }} /></div><span className="tnum w-9 text-xs">{p.progress_percent}%</span></div></Td>
                      <Td>{fmtDate(p.planned_end_date)}</Td>
                      <Td className="tnum text-right">{fmtINR(p.sanctioned_budget)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
