import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Ban, CheckCircle2, FilePlus2, IndianRupee, Landmark, Plus, Trash2, Undo2 } from "lucide-react";
import { DemoTag } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, Select, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { Department } from "@/lib/types";
import { cn, fmtDate, fmtINR, relTime } from "@/lib/utils";

const err = (e: unknown) => toast.error(e instanceof ApiError ? e.message : "Something went wrong");
const todayIso = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const addDays = (iso: string, n: number) => { const d = new Date(iso); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };

export const APPROVAL: Record<string, { label: string; tone: "warning" | "good" | "critical" | "slate" | "info" }> = {
  PROPOSED: { label: "Awaiting Mayor's approval", tone: "warning" },
  RETURNED: { label: "Returned for changes", tone: "info" },
  APPROVED: { label: "Approved", tone: "good" },
  REJECTED: { label: "Not approved", tone: "critical" },
};

export type ProposalFields = {
  name: string; description: string | null; justification?: string | null; department: { id: string; name: string } | null;
  estimated_cost: number | null; start_date: string | null; planned_end_date: string | null;
  milestones?: { title: string; planned_date: string | null }[];
};

/** Councillor: propose a project for their ward, or revise one the Mayor returned. */
export function ProposalDialog({ existing, projectId, trigger }: { existing?: ProposalFields; projectId?: string; trigger?: React.ReactNode }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments"), enabled: open });
  const start0 = addDays(todayIso(), 21);
  const init = () => ({
    name: existing?.name ?? "", description: existing?.description ?? "", justification: existing?.justification ?? "",
    department_id: existing?.department?.id ?? "", estimated_cost: existing?.estimated_cost ? String(existing.estimated_cost) : "",
    start_date: existing?.start_date ?? start0, planned_end_date: existing?.planned_end_date ?? addDays(start0, 120),
    milestones: existing?.milestones?.length
      ? existing.milestones.map((m) => ({ title: m.title, planned_date: m.planned_date ?? "" }))
      : [{ title: "Estimate and technical sanction", planned_date: addDays(start0, 14) }, { title: "Work completed and handed over", planned_date: addDays(start0, 120) }],
  });
  const [f, setF] = useState(init);
  const set = <K extends keyof ReturnType<typeof init>>(k: K, v: ReturnType<typeof init>[K]) => setF((x) => ({ ...x, [k]: v }));
  const m = useMutation({
    mutationFn: () => {
      const body = { ...f, estimated_cost: Number(f.estimated_cost) };
      return projectId
        ? api<{ id: string }>(`/projects/${projectId}/proposal`, { method: "PUT", body })
        : api<{ id: string }>("/projects/proposals", { method: "POST", body });
    },
    onSuccess: (p) => {
      toast.success(projectId ? "Revised proposal sent to the Mayor" : "Proposal sent to the Mayor for approval");
      setOpen(false);
      for (const k of ["projects", "project", "project-approvals"]) void qc.invalidateQueries({ queryKey: [k] });
      nav(`/app/projects/${p.id}`);
    },
    onError: err,
  });
  const msOk = f.milestones.every((x) => x.title.trim().length >= 3 && x.planned_date && x.planned_date >= f.start_date && x.planned_date <= f.planned_end_date);
  const valid = f.name.trim().length >= 5 && f.description.trim().length >= 10 && f.justification.trim().length >= 10 && f.department_id
    && Number(f.estimated_cost) > 0 && f.planned_end_date > f.start_date && f.milestones.length > 0 && msOk;
  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) setF(init()); }}>
      {trigger ? <span onClick={() => setOpen(true)}>{trigger}</span> : <Button onClick={() => setOpen(true)}><FilePlus2 />Propose a project</Button>}
      <DialogContent title={projectId ? "Revise and resubmit" : "Propose a project for your ward"} className="max-w-2xl"
        description="The Mayor reviews the proposal and sanctions funds. Once approved, you report progress and spending here.">
        <div className="grid max-h-[65vh] gap-3 overflow-y-auto pr-1">
          <Field label="Project name" htmlFor="pp-n"><Input id="pp-n" value={f.name} onChange={(e) => set("name", e.target.value)} maxLength={200} placeholder="e.g. Tile paving of inner lanes, Block C" /></Field>
          <Field label="What will be done" htmlFor="pp-d"><Textarea id="pp-d" rows={2} value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
          <Field label="Why the ward needs it" htmlFor="pp-j" hint="Who benefits, the problem today, any petition or ward-meeting decision."><Textarea id="pp-j" rows={2} value={f.justification} onChange={(e) => set("justification", e.target.value)} /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Executing department" htmlFor="pp-dep">
              <Select id="pp-dep" value={f.department_id} onChange={(e) => set("department_id", e.target.value)}>
                <option value="">Select…</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </Select>
            </Field>
            <Field label="Estimated cost (₹)" htmlFor="pp-c" hint={Number(f.estimated_cost) > 0 ? fmtINR(Number(f.estimated_cost)) : undefined}>
              <Input id="pp-c" type="number" min={1} value={f.estimated_cost} onChange={(e) => set("estimated_cost", e.target.value)} />
            </Field>
            <Field label="Proposed start" htmlFor="pp-s"><Input id="pp-s" type="date" value={f.start_date} onChange={(e) => set("start_date", e.target.value)} /></Field>
            <Field label="Planned completion" htmlFor="pp-e"><Input id="pp-e" type="date" min={f.start_date} value={f.planned_end_date} onChange={(e) => set("planned_end_date", e.target.value)} /></Field>
          </div>
          <div>
            <div className="mb-1.5 flex items-center justify-between"><span className="text-[13px] font-medium">Timeline (milestones)</span>
              <Button type="button" size="sm" variant="ghost" disabled={f.milestones.length >= 12}
                onClick={() => set("milestones", [...f.milestones, { title: "", planned_date: f.planned_end_date }])}><Plus />Add milestone</Button></div>
            <ol className="space-y-2">
              {f.milestones.map((ms, i) => (
                <li key={i} className="flex items-center gap-2">
                  <span className="w-5 text-right text-xs text-slate-400">{i + 1}</span>
                  <Input aria-label={`Milestone ${i + 1} title`} value={ms.title} placeholder="Milestone"
                    onChange={(e) => set("milestones", f.milestones.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} />
                  <Input aria-label={`Milestone ${i + 1} date`} type="date" className="w-44" min={f.start_date} max={f.planned_end_date} value={ms.planned_date}
                    onChange={(e) => set("milestones", f.milestones.map((x, j) => (j === i ? { ...x, planned_date: e.target.value } : x)))} />
                  <Button type="button" size="icon" variant="ghost" aria-label="Remove milestone" disabled={f.milestones.length <= 1}
                    onClick={() => set("milestones", f.milestones.filter((_, j) => j !== i))}><Trash2 /></Button>
                </li>
              ))}
            </ol>
            {!msOk && <p className="mt-1 text-xs text-amber-800">Each milestone needs a title and a date between the start and planned completion.</p>}
          </div>
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={!valid} loading={m.isPending} onClick={() => m.mutate()}>{projectId ? "Resubmit to the Mayor" : "Send to the Mayor"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Mayor: approve with a fund sanction, return for changes, or reject. */
export function DecisionPanel({ projectId, estimated }: { projectId: string; estimated: number | null }) {
  const qc = useQueryClient();
  const [amount, setAmount] = useState(estimated ? String(estimated) : "");
  const [note, setNote] = useState("");
  const m = useMutation({
    mutationFn: (decision: "APPROVE" | "RETURN" | "REJECT") => api(`/projects/${projectId}/decision`, {
      method: "POST", body: { decision, sanctioned_amount: decision === "APPROVE" ? Number(amount) : null, note: note.trim() || null },
    }),
    onSuccess: (_, d) => {
      toast.success(d === "APPROVE" ? "Approved and funds sanctioned — councillor and department notified" : d === "RETURN" ? "Returned to the councillor for changes" : "Proposal not approved");
      for (const k of ["projects", "project", "project-approvals"]) void qc.invalidateQueries({ queryKey: [k] });
    },
    onError: err,
  });
  const reasonOk = note.trim().length >= 5;
  return (
    <Card className="border-brand-300 bg-brand-50" data-testid="decision-panel">
      <CardHeader><div className="flex items-center gap-2"><Landmark className="size-4 text-brand-700" /><CardTitle>Your decision</CardTitle></div></CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Amount to sanction (₹)" htmlFor="dec-amt" hint={estimated ? `Requested ${fmtINR(estimated)}${Number(amount) > 0 ? ` · sanctioning ${fmtINR(Number(amount))}` : ""}` : undefined}>
            <Input id="dec-amt" type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} />
          </Field>
          <Field label="Note to the councillor" htmlFor="dec-note" hint="Required when returning or rejecting." optional>
            <Textarea id="dec-note" rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="success" disabled={!(Number(amount) > 0)} loading={m.isPending && m.variables === "APPROVE"} onClick={() => m.mutate("APPROVE")}><CheckCircle2 />Approve &amp; sanction funds</Button>
          <Button variant="outline" disabled={!reasonOk} loading={m.isPending && m.variables === "RETURN"} onClick={() => m.mutate("RETURN")}><Undo2 />Return for changes</Button>
          <Button variant="ghost" className="text-red-700" disabled={!reasonOk} loading={m.isPending && m.variables === "REJECT"} onClick={() => m.mutate("REJECT")}><Ban />Reject</Button>
        </div>
      </CardContent>
    </Card>
  );
}

export type FundRequest = {
  id: string; kind: "INITIAL" | "ADDITIONAL"; amount_requested: number; purpose: string; status: string; approved_amount: number | null;
  requested_by: { full_name: string; role: string } | null; decided_by: { full_name: string; role: string } | null; decided_at: string | null;
  decision_note: string | null; created_at: string; is_demo: boolean; can_decide: boolean;
};

const FUND_TONE: Record<string, "warning" | "good" | "critical" | "slate"> = { PENDING: "warning", APPROVED: "good", REJECTED: "critical" };

/** Fund sanction history, Mayor's decision on extra funds, and the request button for the councillor/department. */
export function FundsCard({ projectId, requests, canRequest }: { projectId: string; requests: FundRequest[]; canRequest: boolean }) {
  const qc = useQueryClient();
  const refresh = () => { for (const k of ["projects", "project", "project-approvals"]) void qc.invalidateQueries({ queryKey: [k] }); };
  const decide = useMutation({
    mutationFn: ({ id, approve, amount, note }: { id: string; approve: boolean; amount?: number; note?: string }) =>
      api(`/projects/${projectId}/fund-requests/${id}/decision`, { method: "POST", body: { approve, approved_amount: approve ? amount : null, note: note || null } }),
    onSuccess: (_, v) => { toast.success(v.approve ? "Additional funds sanctioned" : "Fund request declined"); refresh(); },
    onError: err,
  });
  return (
    <Card data-testid="funds-card">
      <CardHeader>
        <div className="flex items-center gap-2"><IndianRupee className="size-4 text-brand-600" /><CardTitle>Fund sanctions</CardTitle></div>
        {canRequest && <FundRequestDialog projectId={projectId} onDone={refresh} />}
      </CardHeader>
      <CardContent className="space-y-3">
        {requests.length === 0 && <p className="text-sm text-slate-500">No fund requests recorded.</p>}
        {requests.map((r) => (
          <div key={r.id} className="rounded-lg border border-slate-100 p-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{r.kind === "INITIAL" ? "Initial sanction" : "Additional funds"} · {fmtINR(r.amount_requested)} requested</span>
              <span className="flex items-center gap-1"><Badge tone={FUND_TONE[r.status] ?? "slate"}>{r.status === "PENDING" ? "Awaiting Mayor" : r.status.toLowerCase()}</Badge>{r.is_demo && <DemoTag />}</span>
            </div>
            <p className="mt-1 text-slate-600">{r.purpose}</p>
            <p className="mt-1 text-xs text-slate-500">
              {r.requested_by ? `${r.requested_by.full_name} (${r.requested_by.role})` : "—"} · {relTime(r.created_at)}
              {r.approved_amount != null && <> · <b className="text-good-text">sanctioned {fmtINR(r.approved_amount)}</b></>}
              {r.decided_by && <> by {r.decided_by.full_name}{r.decided_at ? `, ${fmtDate(r.decided_at)}` : ""}</>}
            </p>
            {r.decision_note && <p className="mt-1 text-xs italic text-slate-600">“{r.decision_note}”</p>}
            {r.can_decide && <FundDecision r={r} pending={decide.isPending} onDecide={(approve, amount, note) => decide.mutate({ id: r.id, approve, amount, note })} />}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function FundDecision({ r, pending, onDecide }: { r: FundRequest; pending: boolean; onDecide: (approve: boolean, amount?: number, note?: string) => void }) {
  const [amount, setAmount] = useState(String(r.amount_requested));
  const [note, setNote] = useState("");
  return (
    <div className="mt-3 space-y-2 rounded-lg bg-brand-50 p-3">
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Sanction (₹)" htmlFor={`fd-${r.id}`}><Input id={`fd-${r.id}`} type="number" min={1} className="w-40" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        <div className="min-w-48 flex-1"><Field label="Note" htmlFor={`fn-${r.id}`} optional><Input id={`fn-${r.id}`} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Required to decline" /></Field></div>
      </div>
      <div className="flex gap-2">
        <Button size="sm" variant="success" disabled={!(Number(amount) > 0)} loading={pending} onClick={() => onDecide(true, Number(amount), note)}><CheckCircle2 />Sanction</Button>
        <Button size="sm" variant="ghost" className="text-red-700" disabled={note.trim().length < 5} loading={pending} onClick={() => onDecide(false, undefined, note)}><Ban />Decline</Button>
      </div>
    </div>
  );
}

function FundRequestDialog({ projectId, onDone }: { projectId: string; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [purpose, setPurpose] = useState("");
  const m = useMutation({
    mutationFn: () => api(`/projects/${projectId}/fund-requests`, { method: "POST", body: { amount: Number(amount), purpose } }),
    onSuccess: () => { toast.success("Request sent to the Mayor"); setOpen(false); setAmount(""); setPurpose(""); onDone(); },
    onError: err,
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}><Plus />Request more funds</Button>
      <DialogContent title="Request additional funds" description="The Mayor decides. Spending cannot go above the sanctioned amount until this is approved.">
        <Field label="Amount (₹)" htmlFor="fr-a"><Input id="fr-a" type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        <Field label="Why it is needed" htmlFor="fr-p"><Textarea id="fr-p" rows={3} value={purpose} onChange={(e) => setPurpose(e.target.value)} /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={!(Number(amount) > 0) || purpose.trim().length < 10} loading={m.isPending} onClick={() => m.mutate()}>Send request</Button></div>
      </DialogContent>
    </Dialog>
  );
}

type Inbox = {
  proposals: { id: string; code: string; name: string; ward: { number: number; name: string } | null; department: { name: string } | null; estimated_cost: number | null; approval_status: string; proposed_at: string | null; is_demo: boolean }[];
  fund_requests: { id: string; project: { id: string; name: string; code: string; ward: { number: number } | null; sanctioned_budget: number | null; spent: number }; amount_requested: number; purpose: string; created_at: string; is_demo: boolean }[];
  counts: { proposals_awaiting: number; returned: number; fund_requests: number; amount_requested: number };
};

/** Mayor home: everything waiting for the Mayor's approval. */
export function ApprovalsInbox({ className }: { className?: string }) {
  const q = useQuery({ queryKey: ["project-approvals"], queryFn: () => api<Inbox>("/project-approvals"), refetchInterval: 60_000 });
  const d = q.data;
  if (!d) return null;
  const props = d.proposals.filter((p) => p.approval_status === "PROPOSED");
  const total = props.length + d.fund_requests.length;
  return (
    <Card className={cn(total ? "border-brand-300" : "", className)} data-testid="approvals-inbox">
      <CardHeader>
        <div><div className="flex items-center gap-2"><Landmark className="size-4 text-brand-600" /><CardTitle>Awaiting your approval</CardTitle>{total > 0 && <Badge tone="warning">{total}</Badge>}</div>
          <p className="text-xs text-slate-500">Ward project proposals and fund requests from councillors{total ? ` · ${fmtINR(d.counts.amount_requested)} requested` : ""}</p></div>
        <Link to="/app/projects?approval=PENDING" className="text-sm font-medium text-brand-700 hover:underline">All proposals →</Link>
      </CardHeader>
      <CardContent className="px-0">
        {total === 0 ? <p className="px-5 text-sm text-slate-500">Nothing waiting. New proposals from ward councillors will appear here.</p> : (
          <ul className="divide-y divide-slate-100">
            {props.map((p) => (
              <li key={p.id}><Link to={`/app/projects/${p.id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
                <Badge tone="accent">Proposal</Badge>
                <div className="min-w-0 flex-1"><div className="flex items-center gap-1.5 truncate text-sm font-medium">{p.name}{p.is_demo && <DemoTag />}</div>
                  <div className="text-xs text-slate-500">Ward {p.ward?.number} · {p.department?.name}{p.proposed_at ? ` · ${relTime(p.proposed_at)}` : ""}</div></div>
                <span className="tnum text-sm font-semibold">{fmtINR(p.estimated_cost)}</span>
              </Link></li>
            ))}
            {d.fund_requests.map((f) => (
              <li key={f.id}><Link to={`/app/projects/${f.project.id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-slate-50">
                <Badge tone="info">More funds</Badge>
                <div className="min-w-0 flex-1"><div className="flex items-center gap-1.5 truncate text-sm font-medium">{f.project.name}{f.is_demo && <DemoTag />}</div>
                  <div className="text-xs text-slate-500">Ward {f.project.ward?.number} · spent {fmtINR(f.project.spent)} of {fmtINR(f.project.sanctioned_budget)}</div></div>
                <span className="tnum text-sm font-semibold">+{fmtINR(f.amount_requested)}</span>
              </Link></li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
