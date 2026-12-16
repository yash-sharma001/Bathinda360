import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Layers } from "lucide-react";
import { Legend } from "@/components/charts";
import { MapView, type MapPoint } from "@/components/MapView";
import { Callout, Card, CardContent, CardHeader, CardTitle, Label, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Department, Overview } from "@/lib/types";
import type { GisPoint } from "./CommandCentre";

type InfraPoint = { id: string; reference_no: string; issue_type: string; severity: string; status: string; lat: number; lng: number; is_demo: boolean };
type Vehicle = { id: string; registration_no: string; status: string; position: { lat: number; lng: number; state: string; simulated: boolean } | null };
type RouteT = { id: string; code: string; name: string; path: [number, number][] };

const C = { overdue: "#dc3c3d", review: "#f2a600", progress: "#2456d6", resolved: "#94a3b8", infra: "#0b9cb8", vehicle: "#0f1d3a" };
// Sequential single-hue ramp (brand) for the ward choropleth: light → dark.
const RAMP = ["#ffe9d5", "#fed0aa", "#fdab74", "#f9843f", "#e0590b"];

export default function CityMap() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [status, setStatus] = useState("OPEN");
  const [priority, setPriority] = useState("");
  const [dept, setDept] = useState("");
  const [period, setPeriod] = useState("90d");
  const [layers, setLayers] = useState({ complaints: true, infra: false, vehicles: false, choropleth: false });
  const toggle = (k: keyof typeof layers) => setLayers((l) => ({ ...l, [k]: !l[k] }));

  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments") });
  const pts = useQuery({
    queryKey: ["gis-complaints", status, priority, dept, period],
    queryFn: () => api<{ items: GisPoint[] }>("/gis/complaints", { query: { status: status ? [status] : undefined, priority: priority ? [priority] : undefined, department_id: dept || undefined, period } }),
  });
  const infra = useQuery({ queryKey: ["gis-infra"], queryFn: () => api<{ items: InfraPoint[] }>("/gis/infrastructure"), enabled: layers.infra && can("infrastructure:read") });
  const vehicles = useQuery({ queryKey: ["vehicles"], queryFn: () => api<{ items: Vehicle[]; notice: string }>("/sanitation/vehicles"), enabled: layers.vehicles && can("sanitation:read"), refetchInterval: 30_000 });
  const routes = useQuery({ queryKey: ["routes"], queryFn: () => api<{ items: RouteT[] }>("/sanitation/routes"), enabled: layers.vehicles && can("sanitation:read") });
  const overview = useQuery({ queryKey: ["overview", "30d"], queryFn: () => api<Overview>("/analytics/overview", { query: { period: "30d" } }), enabled: layers.choropleth && can("analytics:read") });

  const points: MapPoint[] = useMemo(() => {
    const out: MapPoint[] = [];
    if (layers.complaints) for (const p of pts.data?.items ?? []) {
      const done = ["RESOLVED", "CLOSED", "REJECTED"].includes(p.status);
      out.push({ id: p.id, lat: p.lat, lng: p.lng, title: `${p.reference_no} · ${p.title}${p.is_demo ? " (DEMO)" : ""}`,
        color: done ? C.resolved : p.overdue ? C.overdue : p.status === "SUBMITTED" ? C.review : C.progress, onClick: () => nav(`/app/complaints/${p.id}`) });
    }
    if (layers.infra) for (const i of infra.data?.items ?? []) out.push({ id: `i-${i.id}`, lat: i.lat, lng: i.lng, color: C.infra, title: `${i.reference_no} · ${i.issue_type.replace(/_/g, " ").toLowerCase()} · ${i.status}` });
    return out;
  }, [layers, pts.data, infra.data, nav]);

  const vehiclePoints: MapPoint[] = (layers.vehicles ? vehicles.data?.items ?? [] : []).filter((v) => v.position).map((v) => ({
    id: `v-${v.id}`, lat: v.position!.lat, lng: v.position!.lng, color: C.vehicle, radius: 8,
    title: `${v.registration_no} · ${v.position!.state.toLowerCase().replace("_", " ")}${v.position!.simulated ? " · SIMULATED (DEMO)" : ""}`,
  }));

  const wardFill = useMemo(() => {
    if (!layers.choropleth || !overview.data) return undefined;
    const max = Math.max(1, ...overview.data.by_ward.map((w) => w.open));
    const m = new Map(overview.data.by_ward.map((w) => [w.ward_number, w.open]));
    return (n: number) => { const v = m.get(n) ?? 0; return RAMP[Math.min(RAMP.length - 1, Math.floor((v / max) * (RAMP.length - 1)))]; };
  }, [layers.choropleth, overview.data]);

  const count = pts.data?.items.length ?? 0;
  return (
    <div>
      <PageHeader title="City map" subtitle="Complaints, infrastructure issues and sanitation fleet on OpenStreetMap." />
      <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
        <Card className="h-fit">
          <CardHeader><CardTitle className="flex items-center gap-1.5"><Layers className="size-4" />Layers & filters</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="space-y-2">
              <LayerToggle on={layers.complaints} onClick={() => toggle("complaints")} label={`Complaints (${count})`} />
              {can("infrastructure:read") && <LayerToggle on={layers.infra} onClick={() => toggle("infra")} label="Infrastructure issues (open)" />}
              {can("sanitation:read") && <LayerToggle on={layers.vehicles} onClick={() => toggle("vehicles")} label="Sanitation fleet & routes" demo />}
              {can("analytics:read") && <LayerToggle on={layers.choropleth} onClick={() => toggle("choropleth")} label="Ward shading: open complaints" />}
            </div>
            <div className="space-y-3 border-t border-slate-100 pt-3">
              <div><Label htmlFor="m-status">Status</Label>
                <Select id="m-status" className="mt-1" value={status} onChange={(e) => setStatus(e.target.value)}>
                  <option value="OPEN">Open (all stages)</option><option value="SUBMITTED">Awaiting review</option><option value="IN_PROGRESS">In progress</option>
                  <option value="PENDING_APPROVAL">Awaiting confirmation</option><option value="RESOLVED">Resolved</option><option value="">Any status</option>
                </Select></div>
              <div><Label htmlFor="m-pri">Priority</Label>
                <Select id="m-pri" className="mt-1" value={priority} onChange={(e) => setPriority(e.target.value)}>
                  <option value="">Any</option>{["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((p) => <option key={p}>{p}</option>)}
                </Select></div>
              {can("complaint:read_all") && <div><Label htmlFor="m-dept">Department</Label>
                <Select id="m-dept" className="mt-1" value={dept} onChange={(e) => setDept(e.target.value)}>
                  <option value="">All</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </Select></div>}
              <div><Label htmlFor="m-period">Filed within</Label>
                <Select id="m-period" className="mt-1" value={period} onChange={(e) => setPeriod(e.target.value)}>
                  <option value="7d">7 days</option><option value="30d">30 days</option><option value="90d">90 days</option><option value="all">All time</option>
                </Select></div>
            </div>
            <div className="space-y-1.5 border-t border-slate-100 pt-3">
              <Legend items={[{ label: "Overdue", color: C.overdue }, { label: "Awaiting review", color: C.review }, { label: "In progress", color: C.progress }, { label: "Resolved", color: C.resolved }]} />
              {layers.infra && <Legend items={[{ label: "Infrastructure issue", color: C.infra }]} />}
              {layers.vehicles && <Legend items={[{ label: "Vehicle (simulated)", color: C.vehicle }]} />}
              {layers.choropleth && <div className="flex items-center gap-1 text-xs text-slate-600">Fewer <span className="flex">{RAMP.map((c) => <span key={c} className="h-2.5 w-5" style={{ background: c }} />)}</span> More open</div>}
            </div>
          </CardContent>
        </Card>
        <div className="space-y-3">
          {layers.vehicles && vehicles.data && <Callout tone="demo" title="DEMO DATA">{vehicles.data.notice}</Callout>}
          <MapView points={[...points, ...vehiclePoints]} height="calc(100vh - 230px)" wardFill={wardFill}
            lines={layers.vehicles ? (routes.data?.items ?? []).map((r) => ({ id: r.id, coords: r.path, color: "#0f1d3a", label: `${r.code} · ${r.name} (DEMO route)` })) : []} />
          <p className="text-xs text-slate-500">Map data © OpenStreetMap contributors. Complaint locations in demo records are fictional. Ward polygons are an illustrative grid, not official ward boundaries.</p>
        </div>
      </div>
    </div>
  );
}

function LayerToggle({ on, onClick, label, demo }: { on: boolean; onClick: () => void; label: string; demo?: boolean }) {
  return (
    <label className="flex cursor-pointer items-center gap-2">
      <input type="checkbox" checked={on} onChange={onClick} className="size-4 accent-brand-600" />
      <span>{label}</span>
      {demo && <span className="rounded bg-amber-100 px-1 text-[10px] font-semibold text-amber-900">DEMO</span>}
    </label>
  );
}
