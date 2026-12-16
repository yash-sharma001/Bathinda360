import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ClipboardCheck, Plus } from "lucide-react";
import { ChartCard, GroupedBars, Legend } from "@/components/charts";
import { MapView } from "@/components/MapView";
import { DemoTag } from "@/components/domain";
import {
  Badge, Button, Callout, Card, Dialog, DialogContent, EmptyState, ErrorState, Field, PageHeader, Select, Skeleton, Table, Td, Textarea, Th,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, relTime } from "@/lib/utils";

type Summary = {
  assets: { asset_type: string; GOOD: number; FAIR: number; POOR: number; CRITICAL: number; total: number }[];
  issues: { issue_type: string; OPEN: number; INSPECTED: number; IN_REPAIR: number; RESOLVED: number }[];
  provenance: { latest_record_at: string | null; includes_demo_data: boolean; notes: string[] };
};
type Issue = {
  id: string; reference_no: string; record_type: string; issue_type: string; asset: { id: string; asset_code: string; name: string; asset_type: string } | null;
  ward: { number: number; name: string } | null; department: { name: string } | null; severity: string; status: string; description: string;
  latitude: number | null; longitude: number | null; inspected_at: string | null; inspection_notes: string | null; resolved_at: string | null;
  resolution_notes: string | null; created_at: string; is_demo: boolean;
};
type Asset = { id: string; asset_code: string; asset_type: string; name: string; condition: string; latitude: number | null; longitude: number | null };

/* Asset condition is an ordered scale → single-hue sequential ramp (good = lightest). */
const COND = [{ k: "GOOD", c: "#fed0aa" }, { k: "FAIR", c: "#fdab74" }, { k: "POOR", c: "#e0590b" }, { k: "CRITICAL", c: "#7f2f0f" }] as const;
const STATUS_TONE: Record<string, "critical" | "warning" | "info" | "good"> = { OPEN: "critical", INSPECTED: "warning", IN_REPAIR: "info", RESOLVED: "good" };
const NEXT: Record<string, string[]> = { OPEN: ["INSPECTED", "IN_REPAIR"], INSPECTED: ["IN_REPAIR", "RESOLVED"], IN_REPAIR: ["RESOLVED"], RESOLVED: [] };
const label = (s: string) => s.replace(/_/g, " ").toLowerCase();

export default function Infrastructure() {
  const { can } = useAuth();
  const canManage = can("infrastructure:manage");
  const [status, setStatus] = useState("OPEN_ALL");
  const [type, setType] = useState("");
  const [sel, setSel] = useState<Issue | null>(null);
  const sum = useQuery({ queryKey: ["infra-summary"], queryFn: () => api<Summary>("/infrastructure/summary") });
  const issues = useQuery({
    queryKey: ["infra-issues", status, type],
    queryFn: () => api<{ items: Issue[]; total: number }>("/infrastructure/issues", { query: { status: status === "OPEN_ALL" ? ["OPEN", "INSPECTED", "IN_REPAIR"] : status ? [status] : undefined, issue_type: type || undefined, page_size: 200 } }),
  });
  if (sum.error) return <ErrorState error={sum.error} onRetry={() => sum.refetch()} />;
  const s = sum.data;

  return (
    <div>
      <PageHeader title="Infrastructure monitoring" subtitle="Roads, streetlights, sewerage, drainage and water assets — defects, inspections and repairs."
        actions={canManage ? <NewIssue /> : undefined} />
      {s?.provenance.includes_demo_data && <Callout tone="demo" title="DEMO DATA" className="mb-4">The asset register and issues are fictional until the municipal asset inventory is supplied.</Callout>}
      <div className="grid gap-5 xl:grid-cols-2">
        <ChartCard title="Asset condition" description="Assets by type and condition rating" rows={s?.assets ?? []} height={240}
          columns={[{ key: "asset_type", label: "Asset type", render: (r) => label(r.asset_type) }, ...COND.map((c) => ({ key: c.k, label: label(c.k), align: "right" as const })), { key: "total", label: "Total", align: "right" }]}
          actions={<Legend items={COND.map((c) => ({ label: label(c.k), color: c.c }))} />}>
          {s ? <GroupedBars data={s.assets.map((a) => ({ ...a, label: label(a.asset_type) }))} categoryKey="label" layout="horizontal" series={COND.map((c) => ({ key: c.k, label: label(c.k), color: c.c }))} /> : <Skeleton className="h-full" />}
        </ChartCard>
        <MapView height={300} cluster={false}
          points={(issues.data?.items ?? []).filter((i) => i.latitude != null).map((i) => ({
            id: i.id, lat: i.latitude!, lng: i.longitude!, title: `${i.reference_no} · ${label(i.issue_type)} · ${i.status}`, onClick: () => setSel(i),
            color: i.status === "RESOLVED" ? "#94a3b8" : i.severity === "HIGH" || i.severity === "CRITICAL" ? "#dc3c3d" : "#f2a600",
          }))} />
      </div>
      <Card className="mt-5 overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <Select className="w-48" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
            <option value="OPEN_ALL">All unresolved</option><option value="OPEN">Open</option><option value="INSPECTED">Inspected</option><option value="IN_REPAIR">In repair</option><option value="RESOLVED">Resolved</option><option value="">Any status</option>
          </Select>
          <Select className="w-56" value={type} onChange={(e) => setType(e.target.value)} aria-label="Issue type">
            <option value="">All issue types</option>{s?.issues.map((i) => <option key={i.issue_type} value={i.issue_type}>{label(i.issue_type)}</option>)}
          </Select>
          <span className="ml-auto text-xs text-slate-500">{issues.data ? `${issues.data.total} records` : ""}</span>
        </div>
        {issues.data?.items.length === 0 ? <div className="p-6"><EmptyState icon={ClipboardCheck} title="No issues match" /></div> : (
          <div className="max-h-[520px] overflow-auto">
            <Table>
              <thead><tr><Th>Reference</Th><Th>Issue</Th><Th>Asset</Th><Th>Ward</Th><Th>Severity</Th><Th>Status</Th><Th>Reported</Th></tr></thead>
              <tbody>{issues.data?.items.map((i) => (
                <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setSel(i)}>
                  <Td className="font-mono text-xs">{i.reference_no} {i.is_demo && <DemoTag />}</Td>
                  <Td><div className="font-medium capitalize">{label(i.issue_type)}</div><div className="max-w-xs truncate text-xs text-slate-500">{i.description}</div></Td>
                  <Td className="text-xs">{i.asset?.asset_code ?? "—"}</Td>
                  <Td>{i.ward?.number ?? "—"}</Td>
                  <Td><Badge tone={i.severity === "HIGH" || i.severity === "CRITICAL" ? "critical" : i.severity === "MEDIUM" ? "warning" : "slate"}>{i.severity}</Badge></Td>
                  <Td><Badge tone={STATUS_TONE[i.status]}>{label(i.status)}</Badge></Td>
                  <Td className="whitespace-nowrap text-xs text-slate-500">{relTime(i.created_at)}</Td>
                </tr>))}</tbody>
            </Table>
          </div>
        )}
      </Card>
      {sel && <IssueDialog issue={sel} canManage={canManage} onClose={() => setSel(null)} />}
    </div>
  );
}

function IssueDialog({ issue, canManage, onClose }: { issue: Issue; canManage: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [next, setNext] = useState(NEXT[issue.status][0] ?? "");
  const [note, setNote] = useState("");
  const [cond, setCond] = useState("");
  const m = useMutation({
    mutationFn: () => api(`/infrastructure/issues/${issue.id}`, { method: "PATCH", body: { status: next, note, asset_condition: cond || null } }),
    onSuccess: () => { toast.success("Issue updated"); qc.invalidateQueries({ queryKey: ["infra-issues"] }); qc.invalidateQueries({ queryKey: ["infra-summary"] }); onClose(); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Update failed"),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={`${issue.reference_no} · ${label(issue.issue_type)}`} description={issue.asset ? `${issue.asset.asset_code} — ${issue.asset.name}` : "No linked asset"}>
        <div className="space-y-2 text-sm">
          <p className="text-slate-700">{issue.description}</p>
          <div className="flex flex-wrap gap-2"><Badge tone={STATUS_TONE[issue.status]}>{label(issue.status)}</Badge><Badge>{issue.severity}</Badge>{issue.department && <Badge tone="slate">{issue.department.name}</Badge>}{issue.is_demo && <DemoTag />}</div>
          {issue.inspection_notes && <p className="text-xs text-slate-600"><b>Inspection</b> ({fmtDateTime(issue.inspected_at)}): {issue.inspection_notes}</p>}
          {issue.resolution_notes && <p className="text-xs text-slate-600"><b>Resolution</b> ({fmtDateTime(issue.resolved_at)}): {issue.resolution_notes}</p>}
        </div>
        {canManage && NEXT[issue.status].length > 0 && (
          <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Move to" htmlFor="iss-next"><Select id="iss-next" value={next} onChange={(e) => setNext(e.target.value)}>{NEXT[issue.status].map((n) => <option key={n} value={n}>{label(n)}</option>)}</Select></Field>
              {issue.asset && <Field label="Asset condition" htmlFor="iss-c" optional><Select id="iss-c" value={cond} onChange={(e) => setCond(e.target.value)}><option value="">Unchanged</option>{COND.map((c) => <option key={c.k} value={c.k}>{label(c.k)}</option>)}</Select></Field>}
            </div>
            <Field label="Note" htmlFor="iss-n"><Textarea id="iss-n" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Inspection findings or work done" /></Field>
            <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button disabled={note.trim().length < 3} loading={m.isPending} onClick={() => m.mutate()}>Update</Button></div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function NewIssue() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ record_type: "DEFECT", issue_type: "POTHOLE", asset_id: "", severity: "MEDIUM", description: "" });
  const [pt, setPt] = useState<[number, number] | null>(null);
  const assets = useQuery({ queryKey: ["infra-assets-all"], queryFn: () => api<{ items: Asset[] }>("/infrastructure/assets", { query: { page_size: 500 } }), enabled: open });
  const m = useMutation({
    mutationFn: () => api("/infrastructure/issues", { method: "POST", body: { ...f, asset_id: f.asset_id || null, latitude: pt![0], longitude: pt![1] } }),
    onSuccess: () => { toast.success("Recorded"); setOpen(false); setPt(null); qc.invalidateQueries({ queryKey: ["infra-issues"] }); qc.invalidateQueries({ queryKey: ["infra-summary"] }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  const pickAsset = (id: string) => {
    const a = assets.data?.items.find((x) => x.id === id);
    setF({ ...f, asset_id: id });
    if (a?.latitude != null && a.longitude != null) setPt([a.latitude, a.longitude]);
  };
  const geo = () => navigator.geolocation?.getCurrentPosition((p) => setPt([p.coords.latitude, p.coords.longitude]), () => toast.error("Location unavailable"), { enableHighAccuracy: true, timeout: 10000 });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={() => setOpen(true)}><Plus />Record issue / inspection</Button>
      <DialogContent title="Record a geo-tagged issue or inspection" description="Pick the asset or tap the map to set the location." className="max-w-2xl">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Record type" htmlFor="ni-rt"><Select id="ni-rt" value={f.record_type} onChange={(e) => setF({ ...f, record_type: e.target.value })}><option value="DEFECT">Defect</option><option value="INSPECTION">Inspection</option><option value="MAINTENANCE">Maintenance</option></Select></Field>
          <Field label="Issue type" htmlFor="ni-it"><Select id="ni-it" value={f.issue_type} onChange={(e) => setF({ ...f, issue_type: e.target.value })}>
            {["POTHOLE", "ROAD_DAMAGE", "STREETLIGHT_FAULT", "SEWER_BLOCKAGE", "MANHOLE_COVER_MISSING", "DRAIN_SILTING", "PIPE_LEAK", "TANK_CLEANING_DUE", "ROUTINE_INSPECTION"].map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select></Field>
          <Field label="Asset" htmlFor="ni-a" optional><Select id="ni-a" value={f.asset_id} onChange={(e) => pickAsset(e.target.value)}><option value="">None</option>{assets.data?.items.map((a) => <option key={a.id} value={a.id}>{a.asset_code} — {a.name}</option>)}</Select></Field>
          <Field label="Severity" htmlFor="ni-s"><Select id="ni-s" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{["LOW", "MEDIUM", "HIGH", "CRITICAL"].map((s) => <option key={s}>{s}</option>)}</Select></Field>
        </div>
        <Field label="Description" htmlFor="ni-d"><Textarea id="ni-d" rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="mt-2 flex items-center justify-between text-xs text-slate-500"><span>{pt ? `Location: ${pt[0].toFixed(5)}, ${pt[1].toFixed(5)}` : "Tap the map to set the location"}</span><Button size="sm" variant="link" onClick={geo}>Use my location</Button></div>
        <MapView height={220} pick={(lat, lng) => setPt([lat, lng])} picked={pt} showWards={false} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!pt || f.description.trim().length < 5} loading={m.isPending} onClick={() => m.mutate()}>Save</Button></div>
      </DialogContent>
    </Dialog>
  );
}
