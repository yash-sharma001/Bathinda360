import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FileDown, Printer } from "lucide-react";
import { BathindaMark } from "@/components/domain";
import { Button, ErrorState, Select, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PITCH } from "@/lib/brand";
import type { Overview, WardMatrix } from "@/lib/types";
import { fmtDateTime, fmtNumber, hoursLabel } from "@/lib/utils";

const PERIODS = [
  { v: "7d", l: "Last 7 days" }, { v: "30d", l: "Last 30 days" }, { v: "90d", l: "Last 90 days" },
  { v: "this_month", l: "This month" }, { v: "last_month", l: "Last month" }, { v: "this_year", l: "This year" },
];

const pct = (v: number | null | undefined) => (v == null ? "—" : `${v}%`);

function T({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <table className="w-full border-collapse text-[12px]">
      <thead><tr>{head.map((h, i) => <th key={h} className={`border-b-2 border-navy-900 px-2 py-1.5 font-semibold text-navy-900 ${i ? "text-right" : "text-left"}`}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i} className="break-inside-avoid">{r.map((c, j) => <td key={j} className={`border-b border-slate-200 px-2 py-1 ${j ? "tnum text-right" : ""}`}>{c}</td>)}</tr>)}</tbody>
    </table>
  );
}

/**
 * Printable performance report. "Save as PDF" uses the browser's print dialog, so the PDF is exactly
 * what is on screen: every figure comes from the same analytics endpoints as the dashboards.
 */
export default function Report() {
  const { user, can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const period = sp.get("period") ?? "30d";
  const ov = useQuery({ queryKey: ["overview", "report", period], queryFn: () => api<Overview>("/analytics/overview", { query: { period } }) });
  const wm = useQuery({ queryKey: ["ward-matrix", period], queryFn: () => api<WardMatrix>("/analytics/ward-matrix", { query: { period } }), enabled: can("complaint:read_all") });
  if (ov.error) return <ErrorState error={ov.error} onRetry={() => ov.refetch()} />;
  const d = ov.data, k = d?.kpis, pk = d?.previous_kpis;
  const scope = can("complaint:read_all") ? "City-wide" : user?.department?.name ?? (user?.ward ? `Ward ${user.ward.number}` : "Your scope");

  return (
    <div>
      <div className="no-print mb-5 flex flex-wrap items-center justify-between gap-3">
        <div><h1 className="text-2xl font-semibold tracking-tight">Performance report</h1><p className="text-sm text-slate-500">Choose a period, then save as PDF or print.</p></div>
        <div className="flex gap-2">
          <Select value={period} onChange={(e) => setSp({ period: e.target.value }, { replace: true })} className="w-44" aria-label="Reporting period">
            {PERIODS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
          </Select>
          <Button onClick={() => window.print()} disabled={!d}><FileDown />Save as PDF</Button>
          <Button variant="outline" onClick={() => window.print()} disabled={!d}><Printer />Print</Button>
        </div>
      </div>

      <article className="mx-auto max-w-[900px] rounded-xl border border-slate-200 bg-white p-10 shadow-[var(--shadow-card)] print:max-w-none print:border-0 print:p-0 print:shadow-none">
        <header className="flex items-start justify-between gap-6 border-b-4 border-brand-500 pb-4">
          <div className="flex items-center gap-3">
            <BathindaMark className="size-12" />
            <div>
              <p className="text-lg font-bold text-navy-900">BATHINDA 360 — Grievance performance report</p>
              <p className="text-sm text-slate-600">Municipal Corporation Bathinda · {scope} · {PERIODS.find((x) => x.v === period)?.l ?? period}</p>
            </div>
          </div>
          <div className="text-right text-xs text-slate-500">
            <p>Generated {d ? fmtDateTime(d.provenance.generated_at) : "…"}</p>
            <p>Data as of {d?.provenance.latest_record_at ? fmtDateTime(d.provenance.latest_record_at) : "—"}</p>
            <p>Prepared by: {user?.role.name} account</p>
          </div>
        </header>
        {d?.provenance.includes_demo_data && (
          <p className="mt-3 rounded border border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900">DEMO DATA — all complaints, wards, people and figures in this report are fictional. Not an official statistic.</p>
        )}

        {!d || !k || !pk ? <Skeleton className="mt-6 h-96" /> : (
          <>
            <h2 className="mt-6 text-sm font-bold uppercase tracking-wider text-brand-700">1. Headline figures</h2>
            <div className="mt-2">
              <T head={["Measure", "This period", "Previous period"]} rows={[
                ["Complaints received", fmtNumber(k.received), fmtNumber(pk.received)],
                ["Complaints resolved", fmtNumber(k.resolved), fmtNumber(pk.resolved)],
                ["Resolved within SLA", pct(k.sla_compliance_pct), pct(pk.sla_compliance_pct)],
                ["Average time to resolve", hoursLabel(k.avg_resolution_hours), hoursLabel(pk.avg_resolution_hours)],
                ["Reopened by citizens", fmtNumber(k.reopened), fmtNumber(pk.reopened)],
                ["Citizen rating (out of 5)", k.avg_rating?.toFixed(1) ?? "—", pk.avg_rating?.toFixed(1) ?? "—"],
                ["Open now (snapshot)", fmtNumber(k.open_now), "—"],
                ["Overdue now (snapshot)", fmtNumber(k.overdue_now), "—"],
              ]} />
            </div>

            <h2 className="mt-6 text-sm font-bold uppercase tracking-wider text-brand-700">2. Departments</h2>
            <div className="mt-2">
              <T head={["Department", "Received", "Resolved", "Open", "Overdue now", "Avg time"]}
                rows={d.by_department.map((x) => [x.department_name, x.received, x.resolved, x.open, x.overdue, hoursLabel(x.avg_resolution_hours)])} />
            </div>

            {wm.data && (
              <>
                <h2 className="mt-6 text-sm font-bold uppercase tracking-wider text-brand-700 print:break-before-page">3. Wards</h2>
                <div className="mt-2">
                  <T head={["Ward", "Received", "Resolved", "SLA met", "Avg time", "Open", "Overdue", "Rating"]}
                    rows={wm.data.rows.map((r) => [`${r.ward_number}. ${r.ward_name}`, r.received, r.resolved, pct(r.sla_compliance_pct), hoursLabel(r.avg_resolution_hours), r.open_now, r.overdue_now, r.avg_rating?.toFixed(1) ?? "—"])} />
                </div>
              </>
            )}

            <h2 className="mt-6 text-sm font-bold uppercase tracking-wider text-brand-700">{wm.data ? "4" : "3"}. Most reported problems</h2>
            <div className="mt-2">
              <T head={["Category", "Received", "Resolved", "Open"]} rows={d.by_category.map((c) => [c.category_name, c.received, c.resolved, c.open])} />
            </div>

            <h2 className="mt-6 text-sm font-bold uppercase tracking-wider text-brand-700">{wm.data ? "5" : "4"}. Most overdue complaints</h2>
            <div className="mt-2">
              <T head={["Reference", "Problem", "Department", "Ward", "Overdue by"]} rows={d.overdue.map((o) => [o.reference_no, o.title, o.department ?? "—", o.ward ?? "—", hoursLabel(o.hours_overdue)])} />
            </div>

            <footer className="mt-8 border-t border-slate-200 pt-3 text-[11px] leading-relaxed text-slate-500">
              <p><b>Source:</b> {d.provenance.source}. Figures are computed from complaint records and status history at the time of generation; “open” and “overdue” are snapshots.</p>
              {d.provenance.notes.map((n) => <p key={n}>{n}</p>)}
              <p>No citizen names or contact details are included in this report.{PITCH.enabled ? ` ${PITCH.initiativeLabel}.` : ""}</p>
            </footer>
          </>
        )}
      </article>
    </div>
  );
}
