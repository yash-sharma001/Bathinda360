import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Building2, CheckCircle2, IndianRupee, Plus } from "lucide-react";
import { StatTile } from "@/components/charts";
import { DemoTag } from "@/components/domain";
import { APPROVAL, ProposalDialog } from "@/components/projects";
import { Badge, Button, Callout, Card, Dialog, DialogContent, ErrorState, Field, Input, PageHeader, Select, Skeleton, Table, Td, Textarea, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Department } from "@/lib/types";
import { fmtDate, fmtINR } from "@/lib/utils";

export type Project = {
  id: string; code: string; name: string; description: string | null; department: { id: string; name: string } | null; ward: { number: number; name: string } | null;
  contractor_name: string | null; sanctioned_budget: number | null; spent: number; utilisation_pct: number | null; status: string;
  start_date: string | null; planned_end_date: string | null; actual_end_date: string | null; progress_percent: number; expected_progress: number | null;
  schedule_gap: number; delay_days: number; health: string; is_public: boolean; data_source: string; is_demo: boolean; updated_at: string;
  approval_status: string; estimated_cost: number | null; proposed_at: string | null; proposed_by_councillor: boolean;
};
type List = { items: Project[]; totals: { count: number; budget: number; spent: number; delayed: number; at_risk: number; completed: number }; provenance: { includes_demo_data: boolean; notes: string[] } };

export const HEALTH: Record<string, { tone: "good" | "warning" | "critical" | "slate" | "info"; label: string }> = {
  ON_TRACK: { tone: "good", label: "On track" }, AT_RISK: { tone: "warning", label: "At risk" }, DELAYED: { tone: "critical", label: "Delayed" },
  ON_HOLD: { tone: "slate", label: "On hold" }, COMPLETED: { tone: "info", label: "Completed" }, COMPLETED_LATE: { tone: "warning", label: "Completed late" },
};

export function ProgressBar({ actual, expected }: { actual: number; expected: number | null }) {
  return (
    <div className="relative h-2 w-full rounded-full bg-slate-100" title={`Actual ${actual}%${expected != null ? ` · expected ${expected}%` : ""}`}>
      <div className="h-full rounded-full bg-brand-600" style={{ width: `${actual}%` }} />
      {expected != null && <div className="absolute -top-1 h-4 w-0.5 bg-navy-900" style={{ left: `calc(${Math.min(expected, 100)}% - 1px)` }} aria-hidden />}
    </div>
  );
}

export default function Projects() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const approval = params.get("approval") ?? "APPROVED";
  const [status, setStatus] = useState("");
  const [health, setHealth] = useState("");
  const q = useQuery({ queryKey: ["projects", approval, status, health], queryFn: () => api<List>("/projects", { query: { approval, status: status || undefined, health: health || undefined } }) });
  const isRegister = approval === "APPROVED";
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;
  return (
    <div>
      <PageHeader title="Municipal projects"
        subtitle={can("projects:propose") ? "Projects in your ward. Propose new works to the Mayor; once approved, report progress and spending here." : "Project register with budget, milestones and planned-versus-actual progress, plus ward proposals awaiting approval."}
        actions={can("projects:propose") ? <ProposalDialog /> : can("projects:manage") ? <NewProject /> : undefined} />
      <div className="mb-4 inline-flex rounded-lg border border-slate-200 bg-white p-1 text-sm" role="tablist" aria-label="Approval stage">
        {[["APPROVED", "Approved register"], ["PENDING", "Proposals"], ["REJECTED", "Not approved"]].map(([k, l]) => (
          <button key={k} role="tab" aria-selected={approval === k} onClick={() => setParams(k === "APPROVED" ? {} : { approval: k })}
            className={approval === k ? "rounded-md bg-navy-900 px-3 py-1.5 font-medium text-white" : "rounded-md px-3 py-1.5 text-slate-600 hover:bg-slate-50"}>{l}</button>
        ))}
      </div>
      {d?.provenance.includes_demo_data && <Callout tone="demo" title="DEMO DATA" className="mb-4">{d.provenance.notes[0]}</Callout>}
      {isRegister && <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {!d ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />) : (<>
          <StatTile label="Projects" value={d.totals.count} icon={Building2} tone="info" sub={`${d.totals.completed} completed`} />
          <StatTile label="Sanctioned budget" value={fmtINR(d.totals.budget)} icon={IndianRupee} tone="slate" />
          <StatTile label="Recorded expenditure" value={fmtINR(d.totals.spent)} icon={IndianRupee} tone="accent" sub={d.totals.budget ? `${Math.round((d.totals.spent / d.totals.budget) * 100)}% of budget` : undefined} />
          <StatTile label="Delayed / at risk" value={`${d.totals.delayed} / ${d.totals.at_risk}`} icon={AlertTriangle} tone="critical" />
        </>)}
      </div>}
      <Card className="mt-5 overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <Select className="w-44" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{["PLANNED", "IN_PROGRESS", "ON_HOLD", "COMPLETED", "CANCELLED"].map((s) => <option key={s} value={s}>{s.replace("_", " ").toLowerCase()}</option>)}</Select>
          <Select className="w-56" value={health} onChange={(e) => setHealth(e.target.value)} aria-label="Health"><option value="">Any schedule health</option>{Object.entries(HEALTH).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select>
          <span className="ml-auto flex items-center gap-2 text-xs text-slate-500"><span className="inline-block h-3 w-0.5 bg-navy-900" />expected progress marker</span>
        </div>
        <Table>
          {!isRegister ? (<>
          <thead><tr><Th>Proposal</Th><Th>Department · Ward</Th><Th>Stage</Th><Th>Proposed</Th><Th className="text-right">Requested</Th></tr></thead>
          <tbody>{d?.items.map((p) => (
            <tr key={p.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/app/projects/${p.id}`)}>
              <Td><Link to={`/app/projects/${p.id}`} className="font-medium text-navy-900 hover:underline" onClick={(e) => e.stopPropagation()}>{p.name}</Link>
                <div className="flex items-center gap-1.5 text-xs text-slate-500"><span className="font-mono">{p.code}</span>{p.is_demo && <DemoTag />}</div></Td>
              <Td className="text-xs">{p.department?.name ?? "—"}<div className="text-slate-500">{p.ward ? `Ward ${p.ward.number}` : "City-wide"}</div></Td>
              <Td><Badge tone={APPROVAL[p.approval_status]?.tone ?? "slate"}>{APPROVAL[p.approval_status]?.label ?? p.approval_status}</Badge></Td>
              <Td className="text-xs text-slate-600">{p.proposed_at ? fmtDate(p.proposed_at) : "—"}</Td>
              <Td className="tnum text-right text-sm">{fmtINR(p.estimated_cost)}</Td>
            </tr>))}
            {d && d.items.length === 0 && <tr><Td colSpan={5} className="py-8 text-center text-sm text-slate-500">Nothing here.</Td></tr>}
          </tbody></>) : (<>
          <thead><tr><Th>Project</Th><Th>Department · Ward</Th><Th className="w-52">Progress</Th><Th>Schedule</Th><Th className="text-right">Budget</Th><Th className="text-right">Spent</Th></tr></thead>
          <tbody>{d?.items.map((p) => (
            <tr key={p.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/app/projects/${p.id}`)}>
              <Td><Link to={`/app/projects/${p.id}`} className="font-medium text-navy-900 hover:underline" onClick={(e) => e.stopPropagation()}>{p.name}</Link>
                <div className="flex items-center gap-1.5 text-xs text-slate-500"><span className="font-mono">{p.code}</span>{p.is_demo && <DemoTag />}{p.proposed_by_councillor && <Badge tone="accent" className="text-[10px]">Ward proposal</Badge>}</div></Td>
              <Td className="text-xs">{p.department?.name ?? "—"}<div className="text-slate-500">{p.ward ? `Ward ${p.ward.number}` : "City-wide"}</div></Td>
              <Td><ProgressBar actual={p.progress_percent} expected={p.expected_progress} /><div className="mt-1 text-xs text-slate-500 tnum">{p.progress_percent}%{p.expected_progress != null ? ` (expected ${p.expected_progress}%)` : ""}</div></Td>
              <Td><Badge tone={HEALTH[p.health]?.tone ?? "slate"}>{p.health === "COMPLETED" ? <CheckCircle2 className="size-3" /> : p.health !== "ON_TRACK" ? <AlertTriangle className="size-3" /> : null}{HEALTH[p.health]?.label ?? p.health}</Badge>
                <div className="mt-0.5 text-xs text-slate-500">{p.delay_days > 0 ? `${p.delay_days} days late` : p.planned_end_date ? `due ${fmtDate(p.planned_end_date)}` : ""}</div></Td>
              <Td className="tnum text-right text-sm">{fmtINR(p.sanctioned_budget)}</Td>
              <Td className="tnum text-right text-sm">{fmtINR(p.spent)}<div className="text-xs text-slate-500">{p.utilisation_pct != null ? `${p.utilisation_pct}%` : ""}</div></Td>
            </tr>))}</tbody></>)}
        </Table>
      </Card>
    </div>
  );
}

function NewProject() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { user, can } = useAuth();
  const [open, setOpen] = useState(false);
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments"), enabled: open });
  const [f, setF] = useState({ code: "", name: "", description: "", department_id: user?.department?.id ?? "", contractor_name: "", sanctioned_budget: "", start_date: "", planned_end_date: "" });
  const m = useMutation({
    mutationFn: () => api<Project>("/projects", { method: "POST", body: { ...f, code: f.code.toUpperCase(), description: f.description || null, contractor_name: f.contractor_name || null, sanctioned_budget: f.sanctioned_budget || null, start_date: f.start_date || null, planned_end_date: f.planned_end_date || null } }),
    onSuccess: (p) => { toast.success("Project created"); setOpen(false); qc.invalidateQueries({ queryKey: ["projects"] }); nav(`/app/projects/${p.id}`); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not create"),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={() => setOpen(true)}><Plus />New project</Button>
      <DialogContent title="Register a project" description="Enter only verified figures from sanctioned documents. New projects are not public until approved." className="max-w-2xl">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" htmlFor="np-c" hint="Letters, digits and dashes"><Input id="np-c" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} placeholder="MCB-ROADS-2027-01" /></Field>
          <Field label="Department" htmlFor="np-d"><Select id="np-d" value={f.department_id} disabled={!can("complaint:read_all")} onChange={(e) => setF({ ...f, department_id: e.target.value })}><option value="">Select…</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        </div>
        <Field label="Name" htmlFor="np-n"><Input id="np-n" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Description" htmlFor="np-de" optional><Textarea id="np-de" rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Contractor" htmlFor="np-ct" optional><Input id="np-ct" value={f.contractor_name} onChange={(e) => setF({ ...f, contractor_name: e.target.value })} /></Field>
          <Field label="Sanctioned budget (₹)" htmlFor="np-b" optional><Input id="np-b" type="number" min={0} value={f.sanctioned_budget} onChange={(e) => setF({ ...f, sanctioned_budget: e.target.value })} /></Field>
          <Field label="Start date" htmlFor="np-s" optional><Input id="np-s" type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
          <Field label="Planned completion" htmlFor="np-e" optional><Input id="np-e" type="date" value={f.planned_end_date} onChange={(e) => setF({ ...f, planned_end_date: e.target.value })} /></Field>
        </div>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!f.code || f.name.length < 5 || !f.department_id} loading={m.isPending} onClick={() => m.mutate()}>Create</Button></div>
      </DialogContent>
    </Dialog>
  );
}
