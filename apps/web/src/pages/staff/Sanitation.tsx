import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CalendarCheck, Plus, Recycle, Truck, Users, XCircle } from "lucide-react";
import { ChartCard, GroupedBars, Legend, SERIES, StatTile } from "@/components/charts";
import { MapView } from "@/components/MapView";
import { DemoTag } from "@/components/domain";
import {
  Badge, Button, Callout, Card, Dialog, DialogContent, ErrorState, Field, Input, PageHeader, Select, Skeleton,
  Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Textarea, Th,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtNumber } from "@/lib/utils";

type Summary = {
  period_days: number;
  collection: { COMPLETED: number; PARTIAL: number; MISSED: number; scheduled: number; coverage_pct: number | null };
  trend: { date: string; COMPLETED: number; PARTIAL: number; MISSED: number }[];
  attendance: { date: string | null; workers: number; PRESENT: number; LATE: number; LEAVE: number; ABSENT: number; present_pct: number | null };
  vehicles: Record<string, number>;
  by_ward: { ward_id: string; ward_number: number; ward_name: string; runs: number; missed: number; partial: number; completion_pct: number | null }[];
  missed_pickup_reports: { received: number; open: number };
  provenance: { latest_record_at: string | null; includes_demo_data: boolean; notes: string[] };
};
type Vehicle = { id: string; registration_no: string; vehicle_type: string; capacity_kg: number | null; status: string; gps_source: string; ward: { number: number; name: string } | null; driver: { full_name: string } | null; route: { code: string } | null; position: { lat: number; lng: number; state: string; at: string; simulated: boolean } | null; is_demo: boolean };
type RouteT = { id: string; code: string; name: string; ward: { number: number; name: string } | null; vehicle: { registration_no: string } | null; schedule_days: string[]; shift_start: string | null; shift_end: string | null; stops: unknown[]; path: [number, number][]; last_log: { date: string; status: string } | null; is_demo: boolean };
type Log = { id: string; route: { code: string; name: string }; collection_date: string; status: string; stops_covered: number | null; weight_kg: number | null; notes: string | null; is_demo: boolean };
type Att = { date: string; items: { worker_id: string; employee_code: string; full_name: string; role: string; ward: { number: number } | null; status: string | null; is_demo: boolean }[] };

const LOG_TONE = { COMPLETED: "good", PARTIAL: "warning", MISSED: "critical" } as const;

export default function Sanitation() {
  const { can, user } = useAuth();
  const canWrite = can("sanitation:manage") && (can("complaint:read_all") || user?.department?.code === "SANITATION");
  const sum = useQuery({ queryKey: ["san-summary"], queryFn: () => api<Summary>("/sanitation/summary", { query: { days: 30 } }) });
  const veh = useQuery({ queryKey: ["vehicles"], queryFn: () => api<{ items: Vehicle[]; notice: string; gps_mode: string }>("/sanitation/vehicles"), refetchInterval: 30_000 });
  const routes = useQuery({ queryKey: ["routes"], queryFn: () => api<{ items: RouteT[] }>("/sanitation/routes") });
  const s = sum.data;
  if (sum.error) return <ErrorState error={sum.error} onRetry={() => sum.refetch()} />;

  return (
    <div>
      <PageHeader title="Sanitation intelligence" subtitle="Door-to-door collection, fleet, routes and attendance." actions={canWrite ? <LogCollection routes={routes.data?.items ?? []} /> : undefined} />
      {s?.provenance.includes_demo_data && <Callout tone="demo" title="DEMO DATA" className="mb-4">Workers, vehicles, routes, logs and attendance shown here are fictional. Vehicle positions are simulated along demo routes — no GPS devices are connected.</Callout>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {!s ? Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-28" />) : (<>
          <StatTile label="Route coverage (30d)" value={s.collection.coverage_pct == null ? "—" : `${s.collection.coverage_pct}%`} icon={Recycle} tone="good" sub={`${s.collection.COMPLETED} of ${s.collection.scheduled} runs complete`} />
          <StatTile label="Missed runs (30d)" value={fmtNumber(s.collection.MISSED)} icon={XCircle} tone="critical" sub={`${s.collection.PARTIAL} partial`} />
          <StatTile label="Missed-pickup complaints" value={fmtNumber(s.missed_pickup_reports.received)} icon={Truck} tone="warning" sub={`${s.missed_pickup_reports.open} still open`} hint="Citizen complaints: garbage not collected (30 days)" />
          <StatTile label="Attendance" value={s.attendance.present_pct == null ? "—" : `${s.attendance.present_pct}%`} icon={Users} tone="info" sub={s.attendance.date ? `on ${fmtDate(s.attendance.date)}` : "No records"} />
          <StatTile label="Vehicles active" value={`${s.vehicles.ACTIVE ?? 0} / ${s.vehicles.total}`} icon={Truck} tone="slate" sub={`${s.vehicles.MAINTENANCE ?? 0} in maintenance`} />
        </>)}
      </div>

      <Tabs defaultValue="overview" className="mt-5">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="fleet">Fleet & routes</TabsTrigger>
          <TabsTrigger value="logs">Collection logs</TabsTrigger>
          <TabsTrigger value="attendance">Attendance</TabsTrigger>
        </TabsList>
        <TabsContent value="overview" className="mt-4 grid gap-5 xl:grid-cols-2">
          <ChartCard title="Daily collection runs" description="Scheduled runs per day, by outcome" rows={s?.trend ?? []} height={260}
            columns={[{ key: "date", label: "Date", render: (r) => fmtDate(r.date) }, { key: "COMPLETED", label: "Completed", align: "right" }, { key: "PARTIAL", label: "Partial", align: "right" }, { key: "MISSED", label: "Missed", align: "right" }]}
            actions={<Legend items={[{ label: "Completed", color: SERIES[0] }, { label: "Partial", color: SERIES[1] }, { label: "Missed", color: SERIES[2] }]} />}>
            {s ? <GroupedBars data={s.trend.map((t) => ({ ...t, label: new Date(t.date).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) }))} categoryKey="label"
              stacked series={[{ key: "COMPLETED", label: "Completed", color: SERIES[0] }, { key: "PARTIAL", label: "Partial", color: SERIES[1] }, { key: "MISSED", label: "Missed", color: SERIES[2] }]} /> : <Skeleton className="h-full" />}
          </ChartCard>
          <ChartCard title="Ward completion rate" description="Share of scheduled runs fully completed (30 days)" rows={s?.by_ward ?? []} height={260}
            columns={[{ key: "ward_name", label: "Ward", render: (r) => `${r.ward_number}. ${r.ward_name}` }, { key: "runs", label: "Runs", align: "right" }, { key: "missed", label: "Missed", align: "right" }, { key: "partial", label: "Partial", align: "right" }, { key: "completion_pct", label: "Completion %", align: "right" }]}>
            {s ? <GroupedBars data={s.by_ward.map((w) => ({ ...w, label: `W${w.ward_number}` }))} categoryKey="label" series={[{ key: "completion_pct", label: "Completion %", color: SERIES[0] }]} /> : <Skeleton className="h-full" />}
          </ChartCard>
        </TabsContent>
        <TabsContent value="fleet" className="mt-4 space-y-4">
          {veh.data && <Callout tone="demo">{veh.data.notice}</Callout>}
          <MapView height={380} cluster={false}
            points={(veh.data?.items ?? []).filter((v) => v.position).map((v) => ({ id: v.id, lat: v.position!.lat, lng: v.position!.lng, color: "#0f1d3a", radius: 8, title: `${v.registration_no} · ${v.position!.state}${v.position!.simulated ? " · SIMULATED" : ""}` }))}
            lines={(routes.data?.items ?? []).map((r, i) => ({ id: r.id, coords: r.path, color: SERIES[i % 2], label: `${r.code} · ${r.name}` }))} />
          <Card className="overflow-hidden">
            <Table>
              <thead><tr><Th>Vehicle</Th><Th>Type</Th><Th>Ward</Th><Th>Driver</Th><Th>Route</Th><Th>Status</Th><Th>Position</Th></tr></thead>
              <tbody>{veh.data?.items.map((v) => (
                <tr key={v.id}>
                  <Td className="font-mono text-xs">{v.registration_no} {v.is_demo && <DemoTag />}</Td>
                  <Td className="text-xs">{v.vehicle_type.replace(/_/g, " ").toLowerCase()}{v.capacity_kg ? ` · ${v.capacity_kg} kg` : ""}</Td>
                  <Td>{v.ward ? `${v.ward.number}. ${v.ward.name}` : "—"}</Td>
                  <Td className="text-xs">{v.driver?.full_name ?? "—"}</Td>
                  <Td className="font-mono text-xs">{v.route?.code ?? "—"}</Td>
                  <Td><Badge tone={v.status === "ACTIVE" ? "good" : "warning"}>{v.status}</Badge></Td>
                  <Td className="text-xs">{v.position ? <>{v.position.state.replace("_", " ").toLowerCase()} {v.position.simulated && <Badge tone="demo" className="ml-1 text-[10px]">SIMULATED</Badge>}</> : <span className="text-slate-400">No GPS</span>}</Td>
                </tr>))}</tbody>
            </Table>
          </Card>
        </TabsContent>
        <TabsContent value="logs" className="mt-4"><Logs /></TabsContent>
        <TabsContent value="attendance" className="mt-4"><Attendance canWrite={canWrite} /></TabsContent>
      </Tabs>
    </div>
  );
}

function Logs() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ["san-logs", status, page], queryFn: () => api<{ items: Log[]; total: number; page_size: number }>("/sanitation/collection-logs", { query: { status: status || undefined, page, page_size: 25 } }) });
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center gap-2 border-b border-slate-100 p-3">
        <Select className="w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status"><option value="">All statuses</option><option>COMPLETED</option><option>PARTIAL</option><option>MISSED</option></Select>
        <span className="ml-auto text-xs text-slate-500">{q.data ? `${q.data.total} logs` : ""}</span>
      </div>
      <Table>
        <thead><tr><Th>Date</Th><Th>Route</Th><Th>Status</Th><Th className="text-right">Stops</Th><Th className="text-right">Weight (kg)</Th><Th>Notes</Th></tr></thead>
        <tbody>{q.data?.items.map((l) => (
          <tr key={l.id}><Td>{fmtDate(l.collection_date)}</Td><Td><span className="font-mono text-xs">{l.route.code}</span> {l.is_demo && <DemoTag />}</Td>
            <Td><Badge tone={LOG_TONE[l.status as keyof typeof LOG_TONE] ?? "slate"}>{l.status}</Badge></Td>
            <Td className="tnum text-right">{l.stops_covered ?? "—"}</Td><Td className="tnum text-right">{l.weight_kg ?? "—"}</Td><Td className="text-xs text-slate-600">{l.notes ?? ""}</Td></tr>
        ))}</tbody>
      </Table>
      {q.data && q.data.total > q.data.page_size && (
        <div className="flex justify-end gap-2 border-t border-slate-100 p-3">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <Button size="sm" variant="outline" disabled={page * q.data.page_size >= q.data.total} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </Card>
  );
}

function Attendance({ canWrite }: { canWrite: boolean }) {
  const qc = useQueryClient();
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const [on, setOn] = useState(today);
  const q = useQuery({ queryKey: ["attendance", on], queryFn: () => api<Att>("/sanitation/attendance", { query: { on } }) });
  const mark = useMutation({
    mutationFn: (b: { worker_id: string; status: string }) => api("/sanitation/attendance", { method: "POST", body: { ...b, on } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["attendance", on] }); qc.invalidateQueries({ queryKey: ["san-summary"] }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  const counts = (q.data?.items ?? []).reduce<Record<string, number>>((a, i) => { const k = i.status ?? "UNMARKED"; a[k] = (a[k] ?? 0) + 1; return a; }, {});
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-3">
        <CalendarCheck className="size-4 text-slate-500" />
        <Input type="date" className="w-44" value={on} max={today} onChange={(e) => setOn(e.target.value)} aria-label="Date" />
        <div className="flex flex-wrap gap-1.5 text-xs">{Object.entries(counts).map(([k, v]) => <Badge key={k} tone={k === "PRESENT" ? "good" : k === "ABSENT" ? "critical" : k === "UNMARKED" ? "slate" : "warning"}>{k.toLowerCase()} {v}</Badge>)}</div>
      </div>
      <div className="max-h-[480px] overflow-auto">
        <Table>
          <thead><tr><Th>Code</Th><Th>Name</Th><Th>Role</Th><Th>Ward</Th><Th>Status</Th></tr></thead>
          <tbody>{q.data?.items.map((w) => (
            <tr key={w.worker_id}>
              <Td className="font-mono text-xs">{w.employee_code}</Td><Td>{w.full_name}</Td><Td className="text-xs">{w.role.toLowerCase()}</Td><Td>{w.ward?.number ?? "—"}</Td>
              <Td>{canWrite ? (
                <Select className="h-8 w-32 text-xs" value={w.status ?? ""} disabled={mark.isPending} aria-label={`Attendance for ${w.full_name}`}
                  onChange={(e) => e.target.value && mark.mutate({ worker_id: w.worker_id, status: e.target.value })}>
                  <option value="">Unmarked</option><option>PRESENT</option><option>LATE</option><option>LEAVE</option><option>ABSENT</option>
                </Select>) : <span className="text-xs">{w.status?.toLowerCase() ?? "unmarked"}</span>}</Td>
            </tr>))}</tbody>
        </Table>
      </div>
    </Card>
  );
}

function LogCollection({ routes }: { routes: RouteT[] }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const [f, setF] = useState({ route_id: "", collection_date: today, status: "COMPLETED", stops_covered: "", weight_kg: "", notes: "" });
  const m = useMutation({
    mutationFn: () => api("/sanitation/collection-logs", { method: "POST", body: { ...f, stops_covered: f.stops_covered ? Number(f.stops_covered) : null, weight_kg: f.weight_kg ? Number(f.weight_kg) : null, notes: f.notes || null } }),
    onSuccess: () => { toast.success("Collection logged"); setOpen(false); qc.invalidateQueries({ queryKey: ["san-logs"] }); qc.invalidateQueries({ queryKey: ["san-summary"] }); qc.invalidateQueries({ queryKey: ["routes"] }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={() => setOpen(true)}><Plus />Log collection</Button>
      <DialogContent title="Log a collection run" description="Record today's or a past run. Re-logging the same route and date updates the entry.">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Route" htmlFor="lc-r"><Select id="lc-r" value={f.route_id} onChange={(e) => setF({ ...f, route_id: e.target.value })}><option value="">Select…</option>{routes.map((r) => <option key={r.id} value={r.id}>{r.code} · {r.ward ? `W${r.ward.number}` : ""}</option>)}</Select></Field>
          <Field label="Date" htmlFor="lc-d"><Input id="lc-d" type="date" max={today} value={f.collection_date} onChange={(e) => setF({ ...f, collection_date: e.target.value })} /></Field>
          <Field label="Status" htmlFor="lc-s"><Select id="lc-s" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option>COMPLETED</option><option>PARTIAL</option><option>MISSED</option></Select></Field>
          <Field label="Stops covered" htmlFor="lc-st" optional><Input id="lc-st" type="number" min={0} value={f.stops_covered} onChange={(e) => setF({ ...f, stops_covered: e.target.value })} /></Field>
          <Field label="Weight (kg)" htmlFor="lc-w" optional><Input id="lc-w" type="number" min={0} value={f.weight_kg} onChange={(e) => setF({ ...f, weight_kg: e.target.value })} /></Field>
        </div>
        <Field label="Notes" htmlFor="lc-n" optional><Textarea id="lc-n" rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!f.route_id} loading={m.isPending} onClick={() => m.mutate()}>Save</Button></div>
      </DialogContent>
    </Dialog>
  );
}

