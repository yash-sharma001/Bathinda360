import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowDown, ArrowUp, ArrowUpDown, CheckCircle2, Download, Eye, Gauge, Grid3x3, Map as MapIcon, Search, Timer, Trophy } from "lucide-react";
import { StatTile } from "@/components/charts";
import { MapView } from "@/components/MapView";
import { ProvenanceBar } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, ErrorState, Input, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { Kpis, WardMatrix as WardMatrixT, WardMatrixRow } from "@/lib/types";
import { cn, fmtNumber, hoursLabel } from "@/lib/utils";

const PERIODS = [
  { v: "7d", l: "Last 7 days" },
  { v: "30d", l: "Last 30 days" },
  { v: "90d", l: "Last 90 days" },
  { v: "this_month", l: "This month" },
  { v: "last_month", l: "Last month" },
  { v: "this_year", l: "This year" },
];

// Sequential single-hue ramp (brand), light → dark, for magnitude shading.
const RAMP = ["#fff6ee", "#ffe9d5", "#fed0aa", "#fdab74", "#f9843f"];

/** Minimum complaints in the period before a ward gets a performance band. */
const MIN_FOR_BAND = 5;

type Band = "ATTENTION" | "WATCH" | "ON_TRACK" | "LOW_VOLUME";
const BANDS: Record<Band, { label: string; tone: "critical" | "warning" | "good" | "slate"; icon: React.ElementType; order: number }> = {
  ATTENTION: { label: "Needs attention", tone: "critical", icon: AlertTriangle, order: 0 },
  WATCH: { label: "Watch", tone: "warning", icon: Eye, order: 1 },
  ON_TRACK: { label: "On track", tone: "good", icon: CheckCircle2, order: 2 },
  LOW_VOLUME: { label: "Too few to rate", tone: "slate", icon: Grid3x3, order: 3 },
};

/** Transparent, indicative rule (shown on screen) — not an official rating. */
function bandFor(r: WardMatrixRow, avgOverdue: number): Band {
  if (r.received < MIN_FOR_BAND && r.resolved < MIN_FOR_BAND) return "LOW_VOLUME";
  const sla = r.sla_compliance_pct;
  if ((sla !== null && sla < 60) || (avgOverdue > 0 && r.overdue_now >= avgOverdue * 1.5)) return "ATTENTION";
  if ((sla !== null && sla < 75) || r.overdue_now > avgOverdue) return "WATCH";
  return "ON_TRACK";
}

type SortKey = "ward_number" | "received" | "resolved" | "sla_compliance_pct" | "avg_resolution_hours" | "open_now" | "overdue_now" | "reopened" | "avg_rating" | "band";
const METRICS = [
  { key: "overdue_now", label: "Overdue now", fmt: (v: number | null) => fmtNumber(v), higherIsWorse: true },
  { key: "open_now", label: "Open now", fmt: (v: number | null) => fmtNumber(v), higherIsWorse: true },
  { key: "received", label: "Received in period", fmt: (v: number | null) => fmtNumber(v), higherIsWorse: true },
  { key: "sla_compliance_pct", label: "SLA compliance", fmt: (v: number | null) => (v == null ? "—" : `${v}%`), higherIsWorse: false },
  { key: "avg_resolution_hours", label: "Avg resolution time", fmt: (v: number | null) => hoursLabel(v), higherIsWorse: true },
] as const;
type MetricKey = (typeof METRICS)[number]["key"];

function shade(value: number | null, max: number) {
  if (value == null || max <= 0 || value <= 0) return undefined;
  return RAMP[Math.min(RAMP.length - 1, Math.floor((value / max) * RAMP.length))];
}

function PtsDelta({ current, previous }: { current: number | null; previous: number | null }) {
  if (current == null || previous == null) return null;
  const d = Math.round((current - previous) * 10) / 10;
  if (Math.abs(d) < 1) return <span className="text-[11px] text-slate-400">±0</span>;
  return (
    <span className={cn("inline-flex items-center text-[11px] font-medium", d > 0 ? "text-good-text" : "text-red-700")}>
      {d > 0 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />}{Math.abs(d)} pts
    </span>
  );
}

function CountDelta({ current, previous }: { current: number; previous: number | null }) {
  if (previous == null) return null;
  const d = current - previous;
  if (d === 0) return <span className="text-[11px] text-slate-400">±0</span>;
  return <span className="text-[11px] text-slate-500">{d > 0 ? "+" : "−"}{Math.abs(d)}</span>;
}

function downloadCsv(rows: (WardMatrixRow & { band: Band })[], period: string) {
  const head = ["Ward", "Ward name", "Councillor", "Received", "Resolved", "SLA compliance %", "Avg resolution (h)", "Open now", "Overdue now", "Critical open", "Reopened", "Avg rating", "Ratings", "Top category", "Band (indicative)", "Data"];
  const esc = (v: unknown) => { const s = v == null ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const lines = [head, ...rows.map((r) => [r.ward_number, r.ward_name, r.councillor, r.received, r.resolved, r.sla_compliance_pct, r.avg_resolution_hours, r.open_now, r.overdue_now, r.critical_open, r.reopened, r.avg_rating, r.feedback_count, r.top_category, BANDS[r.band].label, r.is_demo ? "DEMO (fictional)" : ""])]
    .map((l) => l.map(esc).join(","));
  const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `bathinda360-ward-matrix-${period}.csv` });
  a.click();
  URL.revokeObjectURL(url);
}

export default function WardMatrix() {
  const nav = useNavigate();
  const [period, setPeriod] = useState("30d");
  const [view, setView] = useState<"table" | "map">("table");
  const [metric, setMetric] = useState<MetricKey>("overdue_now");
  const [search, setSearch] = useState("");
  const [bandFilter, setBandFilter] = useState<Band | "">("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "band", dir: 1 });
  const q = useQuery({ queryKey: ["ward-matrix", period], queryFn: () => api<WardMatrixT>("/analytics/ward-matrix", { query: { period } }) });
  const d = q.data;

  const avgOverdue = useMemo(() => (d && d.rows.length ? d.rows.reduce((a, r) => a + r.overdue_now, 0) / d.rows.length : 0), [d]);
  const rows = useMemo(() => (d?.rows ?? []).map((r) => ({ ...r, band: bandFor(r, avgOverdue) })), [d, avgOverdue]);
  const max = useMemo(() => ({
    overdue_now: Math.max(0, ...rows.map((r) => r.overdue_now)),
    open_now: Math.max(0, ...rows.map((r) => r.open_now)),
  }), [rows]);

  const visible = useMemo(() => {
    const s = search.trim().toLowerCase();
    const out = rows.filter((r) => (!bandFilter || r.band === bandFilter)
      && (!s || String(r.ward_number) === s || r.ward_name.toLowerCase().includes(s) || (r.councillor ?? "").toLowerCase().includes(s)));
    const val = (r: (typeof rows)[number]): number => {
      if (sort.key === "band") return BANDS[r.band].order * 10_000 - r.overdue_now; // worst band first, then most overdue
      const v = r[sort.key];
      return v == null ? Number.NEGATIVE_INFINITY : v;
    };
    return [...out].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va === vb) return a.ward_number - b.ward_number;
      if (va === Number.NEGATIVE_INFINITY) return 1;
      if (vb === Number.NEGATIVE_INFINITY) return -1;
      return (va - vb) * sort.dir;
    });
  }, [rows, search, bandFilter, sort]);

  const counts = useMemo(() => rows.reduce((a, r) => ({ ...a, [r.band]: (a[r.band] ?? 0) + 1 }), {} as Partial<Record<Band, number>>), [rows]);
  const rated = rows.filter((r) => r.band !== "LOW_VOLUME" && r.sla_compliance_pct != null);
  const best = rated.length ? rated.reduce((a, b) => ((b.sla_compliance_pct ?? 0) > (a.sla_compliance_pct ?? 0) ? b : a)) : null;
  const mostOverdue = rows.length ? rows.reduce((a, b) => (b.overdue_now > a.overdue_now ? b : a)) : null;

  const m = METRICS.find((x) => x.key === metric)!;
  const byNumber = useMemo(() => new Map(rows.map((r) => [r.ward_number, r])), [rows]);
  const metricMax = Math.max(0, ...rows.map((r) => (r[metric] as number | null) ?? 0));
  const wardFill = useMemo(() => (n: number) => {
    const r = byNumber.get(n);
    const v = r?.[metric] as number | null | undefined;
    if (v == null) return "#f1f5f9";
    const t = m.higherIsWorse ? v / (metricMax || 1) : 1 - v / 100;
    return RAMP[Math.min(RAMP.length - 1, Math.max(0, Math.floor(t * RAMP.length)))];
  }, [byNumber, metric, metricMax, m]);
  const wardLabel = useMemo(() => (n: number) => {
    const r = byNumber.get(n);
    return r ? `${m.label}: ${m.fmt(r[metric] as number | null)}${r.councillor ? `<br/>Councillor: ${r.councillor}` : ""}` : undefined;
  }, [byNumber, metric, m]);

  const sortBy = (key: SortKey) => setSort((s) => (s.key === key ? { key, dir: (s.dir * -1) as 1 | -1 } : { key, dir: key === "ward_number" || key === "band" ? 1 : -1 }));
  const SortTh = ({ k, children, right }: { k: SortKey; children: React.ReactNode; right?: boolean }) => (
    <Th className={cn(right && "text-right")} aria-sort={sort.key === k ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
      <button onClick={() => sortBy(k)} className={cn("inline-flex items-center gap-1 uppercase hover:text-navy-800", sort.key === k && "text-navy-800")}>
        {children}{sort.key === k ? (sort.dir === 1 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />) : <ArrowUpDown className="size-3 opacity-40" />}
      </button>
    </Th>
  );

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const city: Kpis | undefined = d?.city;

  return (
    <div>
      <PageHeader
        eyebrow={`City-wide · ${rows.length || "—"} wards`}
        title="Ward performance matrix"
        subtitle="Every ward side by side: complaint volume, resolution speed, SLA compliance, backlog and citizen ratings. Click a ward for its full dashboard."
        actions={
          <>
            <Select value={period} onChange={(e) => setPeriod(e.target.value)} className="w-40" aria-label="Reporting period">
              {PERIODS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
            </Select>
            <Button variant="outline" disabled={!rows.length} onClick={() => downloadCsv(visible, period)}><Download />Matrix (CSV)</Button>
          </>
        }
      />
      <ProvenanceBar p={d?.provenance} period={d?.period} />

      <div className="mt-4 grid grid-cols-2 gap-3 xl:grid-cols-5">
        {!city ? Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-28" />) : (
          <>
            <StatTile label="City SLA compliance" value={city.sla_compliance_pct == null ? "—" : `${city.sla_compliance_pct}%`} icon={Gauge} sub={<span className="text-xs text-slate-500">{fmtNumber(city.resolved)} resolved in period</span>} />
            <StatTile label="City avg resolution" value={hoursLabel(city.avg_resolution_hours)} icon={Timer} tone="accent" sub={<span className="text-xs text-slate-500">{fmtNumber(city.overdue_now)} overdue now</span>} />
            <button className="text-left" onClick={() => setBandFilter(bandFilter === "ATTENTION" ? "" : "ATTENTION")} aria-pressed={bandFilter === "ATTENTION"}>
              <StatTile label="Wards needing attention" value={fmtNumber(counts.ATTENTION ?? 0)} icon={AlertTriangle} tone="critical" sub={<span className="text-xs text-slate-500">{counts.WATCH ?? 0} on watch · {counts.ON_TRACK ?? 0} on track</span>} />
            </button>
            <StatTile label="Best SLA compliance" value={best ? `Ward ${best.ward_number}` : "—"} icon={Trophy} tone="good" sub={best ? <span className="text-xs text-slate-500">{best.sla_compliance_pct}% · {best.resolved} resolved</span> : undefined} />
            <StatTile label="Largest overdue backlog" value={mostOverdue && mostOverdue.overdue_now > 0 ? `Ward ${mostOverdue.ward_number}` : "—"} icon={AlertTriangle} tone="warning" sub={mostOverdue && mostOverdue.overdue_now > 0 ? <span className="text-xs text-slate-500">{mostOverdue.overdue_now} overdue · {mostOverdue.open_now} open</span> : undefined} />
          </>
        )}
      </div>

      <Card className="mt-5">
        <CardHeader className="flex-wrap items-center">
          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-0.5" role="tablist" aria-label="View">
            {([["table", "Table", Grid3x3], ["map", "Map", MapIcon]] as const).map(([v, l, I]) => (
              <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}
                className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium", view === v ? "bg-white text-navy-900 shadow-sm" : "text-slate-500 hover:text-navy-800")}>
                <I className="size-3.5" />{l}
              </button>
            ))}
          </div>
          {view === "table" ? (
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
                <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Ward no., name or councillor" className="h-9 w-60 pl-8" aria-label="Search wards" />
              </div>
              <Select value={bandFilter} onChange={(e) => setBandFilter(e.target.value as Band | "")} className="h-9 w-44" aria-label="Band">
                <option value="">All bands</option>
                {(Object.keys(BANDS) as Band[]).map((b) => <option key={b} value={b}>{BANDS[b].label} ({counts[b] ?? 0})</option>)}
              </Select>
            </div>
          ) : (
            <Select value={metric} onChange={(e) => setMetric(e.target.value as MetricKey)} className="h-9 w-56" aria-label="Map metric">
              {METRICS.map((x) => <option key={x.key} value={x.key}>Shade by: {x.label}</option>)}
            </Select>
          )}
        </CardHeader>

        {view === "map" ? (
          <CardContent>
            <MapView height={560} wardFill={rows.length ? wardFill : undefined} wardLabel={wardLabel} cluster={false}
              onWardClick={(n) => { const r = byNumber.get(n); if (r) nav(`/app/wards/${r.ward_id}`); }} />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
              <div className="flex items-center gap-2">
                {m.higherIsWorse ? "Lower" : "Higher"} <span className="flex">{RAMP.map((c) => <span key={c} className="h-2.5 w-6" style={{ background: c }} />)}</span> {m.higherIsWorse ? "Higher" : "Lower"} {m.label.toLowerCase()}
                <span className="ml-2 text-slate-400">Darker = needs more attention</span>
              </div>
              <span>Hover a ward for its figures; click to open its dashboard.</span>
            </div>
          </CardContent>
        ) : (
          <CardContent className="px-0 pb-0">
            {!d ? <div className="px-5 pb-5"><Skeleton className="h-96" /></div> : (
              <Table className="[&_td]:py-2 [&_td]:px-2.5 [&_th]:px-2.5">
                <thead>
                  <tr>
                    <SortTh k="ward_number">Ward</SortTh>
                    <SortTh k="band">Band</SortTh>
                    <SortTh k="received" right>Received</SortTh>
                    <SortTh k="resolved" right>Resolved</SortTh>
                    <SortTh k="sla_compliance_pct">SLA met</SortTh>
                    <SortTh k="avg_resolution_hours" right>Avg time</SortTh>
                    <SortTh k="open_now" right>Open</SortTh>
                    <SortTh k="overdue_now" right>Overdue</SortTh>
                    <SortTh k="reopened" right>Reopened</SortTh>
                    <SortTh k="avg_rating" right>Rating</SortTh>
                    <Th>Top issue</Th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="bg-navy-50/50 font-medium">
                    <Td className="whitespace-nowrap"><span className="text-navy-900">City total</span><div className="text-xs font-normal text-slate-500">All {rows.length} wards</div></Td>
                    <Td />
                    <Td className="tnum text-right">{fmtNumber(city?.received)}</Td>
                    <Td className="tnum text-right">{fmtNumber(city?.resolved)}</Td>
                    <Td className="tnum">{city?.sla_compliance_pct == null ? "—" : `${city.sla_compliance_pct}%`}</Td>
                    <Td className="tnum text-right">{hoursLabel(city?.avg_resolution_hours)}</Td>
                    <Td className="tnum text-right">{fmtNumber(city?.open_now)}</Td>
                    <Td className="tnum text-right">{fmtNumber(city?.overdue_now)}</Td>
                    <Td className="tnum text-right">{fmtNumber(city?.reopened)}</Td>
                    <Td className="tnum text-right">{city?.avg_rating == null ? "—" : city.avg_rating.toFixed(1)}</Td>
                    <Td />
                  </tr>
                  {visible.map((r) => {
                    const B = BANDS[r.band];
                    return (
                      <tr key={r.ward_id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/app/wards/${r.ward_id}`)}>
                        <Td className="whitespace-nowrap">
                          <Link to={`/app/wards/${r.ward_id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-navy-900 hover:text-brand-700 hover:underline">
                            {r.ward_number}. {r.ward_name}
                          </Link>
                          <div className="max-w-48 truncate text-xs text-slate-500">{r.councillor ?? "No councillor on record"}</div>
                        </Td>
                        <Td className="whitespace-nowrap"><Badge tone={B.tone}><B.icon className="size-3" />{B.label}</Badge></Td>
                        <Td className="tnum whitespace-nowrap text-right">{r.received}<div><CountDelta current={r.received} previous={r.previous.received} /></div></Td>
                        <Td className="tnum text-right">{r.resolved}</Td>
                        <Td className="min-w-36 whitespace-nowrap">
                          {r.sla_compliance_pct == null ? <span className="text-slate-400">—</span> : (
                            <div>
                              <div className="flex items-center justify-between gap-2"><span className="tnum">{r.sla_compliance_pct}%</span><PtsDelta current={r.sla_compliance_pct} previous={r.previous.sla_compliance_pct} /></div>
                              <div className="mt-1 h-1.5 rounded-full bg-slate-100" aria-hidden><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${r.sla_compliance_pct}%` }} /></div>
                            </div>
                          )}
                        </Td>
                        <Td className="tnum whitespace-nowrap text-right">{hoursLabel(r.avg_resolution_hours)}</Td>
                        <Td className="tnum text-right" style={{ background: shade(r.open_now, max.open_now) }}>{r.open_now}</Td>
                        <Td className="tnum text-right font-medium" style={{ background: shade(r.overdue_now, max.overdue_now) }}>
                          {r.overdue_now}{r.critical_open > 0 && <div className="text-[11px] font-normal text-red-700">{r.critical_open} critical</div>}
                        </Td>
                        <Td className="tnum text-right">{r.reopened}</Td>
                        <Td className="tnum whitespace-nowrap text-right">{r.avg_rating == null ? "—" : r.avg_rating.toFixed(1)}<div className="text-[11px] text-slate-400">{r.feedback_count ? `${r.feedback_count} ratings` : ""}</div></Td>
                        <Td className="max-w-36 truncate text-xs text-slate-600" title={r.top_category ?? undefined}>{r.top_category ?? "—"}</Td>
                      </tr>
                    );
                  })}
                  {visible.length === 0 && <tr><Td colSpan={11} className="py-8 text-center text-slate-500">No wards match these filters.</Td></tr>}
                </tbody>
              </Table>
            )}
          </CardContent>
        )}
      </Card>

      <Card className="mt-4">
        <CardHeader><CardTitle className="text-sm">How to read this matrix</CardTitle></CardHeader>
        <CardContent className="grid gap-x-8 gap-y-1.5 text-xs leading-relaxed text-slate-600 md:grid-cols-2">
          <p><strong className="text-navy-800">Received, resolved, SLA met, avg time, reopened and rating</strong> cover the selected period. <strong className="text-navy-800">Open</strong> and <strong className="text-navy-800">overdue</strong> are the backlog right now. Small figures under a value compare with the previous period of the same length.</p>
          <p><strong className="text-navy-800">Shading</strong> on Open and Overdue is relative to the highest ward; darker cells carry more backlog.</p>
          <p><strong className="text-navy-800">Bands are an indicative rule, not an official rating:</strong> <em>Needs attention</em> = SLA met below 60% or overdue backlog at least 1.5× the ward average; <em>Watch</em> = SLA met below 75% or overdue above the ward average; wards with fewer than {MIN_FOR_BAND} complaints are not rated.</p>
          <p>Ward boundaries and every complaint in this demo are <strong className="text-amber-800">fictional DEMO data</strong>. Ward assignment uses the location pin or the ward the citizen selected.</p>
        </CardContent>
      </Card>
    </div>
  );
}
