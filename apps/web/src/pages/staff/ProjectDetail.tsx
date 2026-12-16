import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, CheckCircle2, Circle, Clock, Eye, EyeOff, IndianRupee, Landmark, Pencil, Plus } from "lucide-react";
import { DemoTag } from "@/components/domain";
import { MapView } from "@/components/MapView";
import { Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, ErrorState, Field, Input, Select, Skeleton, Table, Td, Textarea, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { cn, fmtDate, fmtINR, relTime } from "@/lib/utils";
import { HEALTH, ProgressBar, type Project } from "./Projects";
import { APPROVAL, DecisionPanel, FundsCard, ProposalDialog, type FundRequest } from "@/components/projects";

type Person = { full_name: string; role: string } | null;

type Detail = Project & {
  can_manage: boolean; can_report: boolean; can_decide: boolean; can_resubmit: boolean; can_request_funds: boolean;
  latitude: number | null; longitude: number | null;
  approval: { status: string; proposed_by: Person; proposed_at: string | null; justification: string | null; estimated_cost: number | null; decided_by: Person; decided_at: string | null; decision_note: string | null };
  fund_requests: FundRequest[];
  milestones: { id: string; title: string; sequence: number; planned_date: string | null; actual_date: string | null; status: string; slip_days: number; is_demo: boolean }[];
  updates: { id: string; progress_percent: number; note: string; is_public: boolean; author: string | null; created_at: string; is_demo: boolean }[];
  expenditures: { id: string; amount: number; spent_on: string; description: string; voucher_ref: string | null; is_demo: boolean; recorded_by: Person }[];
};

export default function ProjectDetail() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["project", id], queryFn: () => api<Detail>(`/projects/${id}`) });
  const set = (p: Detail) => { qc.setQueryData(["project", id], p); qc.invalidateQueries({ queryKey: ["projects"] }); };
  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Detail>(`/projects/${id}`, { method: "PATCH", body }),
    onSuccess: (p) => { set(p); toast.success("Project updated"); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Update failed"),
  });
  const milestone = useMutation({
    mutationFn: (mid: string) => api<Detail>(`/projects/${id}/milestones/${mid}`, { method: "PATCH", body: { actual_date: new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }) } }),
    onSuccess: (p) => { set(p); toast.success("Milestone marked done"); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Update failed"),
  });
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const p = q.data;
  if (!p) return <Skeleton className="h-96" />;
  const h = HEALTH[p.health] ?? { tone: "slate" as const, label: p.health };
  const closed = ["COMPLETED", "CANCELLED"].includes(p.status);
  const approved = p.approval_status === "APPROVED";
  const ap = APPROVAL[p.approval_status] ?? { label: p.approval_status, tone: "slate" as const };

  return (
    <div>
      <Link to="/app/projects" className="mb-3 inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-navy-900"><ArrowLeft className="size-4" />All projects</Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-sm text-brand-700">{p.code}</span>{approved ? <><Badge tone={h.tone}>{h.label}</Badge><Badge tone="slate">{p.status.replace("_", " ").toLowerCase()}</Badge></> : <Badge tone={ap.tone}>{ap.label}</Badge>}{p.is_demo && <DemoTag />}
            {p.is_public ? <Badge tone="accent"><Eye className="size-3" />On transparency portal</Badge> : <Badge tone="slate"><EyeOff className="size-3" />Internal</Badge>}</div>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-tight text-navy-950">{p.name}</h1>
          <p className="mt-1 text-sm text-slate-500">{p.department?.name ?? "—"} · {p.ward ? `Ward ${p.ward.number} – ${p.ward.name}` : "City-wide"} · Contractor: {p.contractor_name ?? "—"}</p>
        </div>
        {(p.can_report || p.can_manage || p.can_resubmit) && (
          <div className="flex flex-wrap gap-2">
            {p.can_resubmit && <ProposalDialog projectId={p.id} existing={{ ...p, justification: p.approval.justification, estimated_cost: p.approval.estimated_cost }} trigger={<Button><Pencil />Revise and resubmit</Button>} />}
            {p.can_report && !closed && <ProgressUpdate id={id} current={p.progress_percent} onDone={set} />}
            {p.can_report && <Expenditure id={id} onDone={set} />}
            {p.can_manage && approved && <><Select className="w-40" value={p.status} aria-label="Project status" disabled={patch.isPending} onChange={(e) => patch.mutate({ status: e.target.value })}>
              {["PLANNED", "IN_PROGRESS", "ON_HOLD", "COMPLETED", "CANCELLED"].map((s) => <option key={s} value={s}>{s.replace("_", " ").toLowerCase()}</option>)}
            </Select>
            <Button variant="outline" loading={patch.isPending} onClick={() => patch.mutate({ is_public: !p.is_public })}>{p.is_public ? <><EyeOff />Unpublish</> : <><Eye />Publish to portal</>}</Button></>}
          </div>
        )}
      </div>
      {p.is_demo && <Callout tone="demo" title="DEMO DATA" className="mb-4">This project, its contractor and every amount are fictional — not real municipal expenditure.</Callout>}
      {p.approval.proposed_by && (
        <Card className="mb-5" data-testid="approval-card">
          <CardHeader><div className="flex items-center gap-2"><Landmark className="size-4 text-brand-600" /><CardTitle>Ward proposal &amp; approval</CardTitle></div><Badge tone={ap.tone}>{ap.label}</Badge></CardHeader>
          <CardContent className="grid gap-4 text-sm md:grid-cols-3">
            <div className="md:col-span-2 space-y-2">
              <p><span className="text-slate-500">Proposed by</span> <b>{p.approval.proposed_by.full_name}</b> ({p.approval.proposed_by.role}){p.approval.proposed_at ? ` · ${fmtDate(p.approval.proposed_at)}` : ""}</p>
              {p.approval.justification && <div><div className="text-xs font-medium text-slate-500">Why the ward needs it</div><p className="text-slate-700">{p.approval.justification}</p></div>}
              {p.approval.decided_by && <p className="rounded-lg bg-slate-50 p-2.5"><span className="text-slate-500">Decision by</span> <b>{p.approval.decided_by.full_name}</b>{p.approval.decided_at ? ` · ${fmtDate(p.approval.decided_at)}` : ""}{p.approval.decision_note ? <> — <i>“{p.approval.decision_note}”</i></> : null}</p>}
            </div>
            <dl className="space-y-2">
              <div><dt className="text-xs text-slate-500">Requested</dt><dd className="tnum font-semibold">{fmtINR(p.approval.estimated_cost)}</dd></div>
              <div><dt className="text-xs text-slate-500">Sanctioned</dt><dd className="tnum font-semibold text-good-text">{p.sanctioned_budget != null ? fmtINR(p.sanctioned_budget) : "—"}</dd></div>
              <div><dt className="text-xs text-slate-500">Timeline</dt><dd>{fmtDate(p.start_date)} → {fmtDate(p.planned_end_date)}</dd></div>
            </dl>
          </CardContent>
        </Card>
      )}
      {p.can_decide && <div className="mb-5"><DecisionPanel projectId={p.id} estimated={p.approval.estimated_cost} /></div>}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>{approved ? "Planned vs actual" : "Proposed schedule"}</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <div><div className="mb-1.5 flex justify-between text-sm"><span>Physical progress <b className="tnum">{p.progress_percent}%</b></span>{p.expected_progress != null && <span className="text-slate-500">Expected by today: <span className="tnum">{p.expected_progress}%</span></span>}</div>
                <ProgressBar actual={p.progress_percent} expected={p.expected_progress} /></div>
              <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
                <div><dt className="text-xs text-slate-500">Start</dt><dd>{fmtDate(p.start_date)}</dd></div>
                <div><dt className="text-xs text-slate-500">Planned completion</dt><dd>{fmtDate(p.planned_end_date)}</dd></div>
                <div><dt className="text-xs text-slate-500">Actual completion</dt><dd>{fmtDate(p.actual_end_date)}</dd></div>
                <div><dt className="text-xs text-slate-500">Delay</dt><dd className={cn(p.delay_days > 0 && "font-semibold text-red-700")}>{p.delay_days > 0 ? `${p.delay_days} days` : "None"}</dd></div>
              </dl>
              <p className="text-xs text-slate-500">Expected progress assumes even progress between start and planned completion.</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Milestones</CardTitle></CardHeader>
            <CardContent>
              <ol className="space-y-3">{p.milestones.map((m) => (
                <li key={m.id} className="flex items-start gap-3 text-sm">
                  {m.status === "DONE" ? <CheckCircle2 className="mt-0.5 size-4 text-good-text" /> : m.status === "DELAYED" ? <Clock className="mt-0.5 size-4 text-red-600" /> : <Circle className="mt-0.5 size-4 text-slate-300" />}
                  <div className="flex-1"><div className="font-medium">{m.title}</div>
                    <div className="text-xs text-slate-500">Planned {fmtDate(m.planned_date)}{m.actual_date ? ` · done ${fmtDate(m.actual_date)}` : ""}{m.slip_days > 0 ? ` · ${m.slip_days} days ${m.actual_date ? "late" : "overdue"}` : ""}</div></div>
                  {p.can_report && m.status !== "DONE" && <Button size="sm" variant="ghost" loading={milestone.isPending && milestone.variables === m.id} onClick={() => milestone.mutate(m.id)}>Mark done</Button>}
                </li>))}
                {p.milestones.length === 0 && <li className="text-sm text-slate-500">No milestones defined.</li>}
              </ol>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Progress updates</CardTitle></CardHeader>
            <CardContent className="space-y-3">{p.updates.map((u) => (
              <div key={u.id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
                <div className="flex justify-between text-xs text-slate-500"><span><b className="text-slate-700">{u.progress_percent}%</b> · {u.author ?? "—"}{u.is_public ? " · public" : ""}</span><span>{relTime(u.created_at)}</span></div>
                <p className="mt-0.5 text-slate-700">{u.note}</p>
              </div>))}
              {p.updates.length === 0 && <p className="text-sm text-slate-500">No updates yet.</p>}
            </CardContent>
          </Card>
        </div>
        <div className="space-y-5">
          <Card>
            <CardHeader><CardTitle>Budget & expenditure</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <div className="flex items-end justify-between"><div><div className="text-xs text-slate-500">Spent</div><div className="text-xl font-semibold tnum">{fmtINR(p.spent)}</div></div><div className="text-right"><div className="text-xs text-slate-500">Sanctioned</div><div className="tnum">{fmtINR(p.sanctioned_budget)}</div></div></div>
              {p.utilisation_pct != null && <div className="h-2 rounded-full bg-slate-100"><div className={cn("h-full rounded-full", p.utilisation_pct > 100 ? "bg-critical" : "bg-brand-500")} style={{ width: `${Math.min(100, p.utilisation_pct)}%` }} /></div>}
              <Table className="text-xs"><thead><tr><Th>Date</Th><Th>Item</Th><Th className="text-right">Amount</Th></tr></thead>
                <tbody>{p.expenditures.map((e) => <tr key={e.id}><Td>{fmtDate(e.spent_on)}</Td><Td>{e.description}{e.voucher_ref && <div className="font-mono text-[10px] text-slate-400">{e.voucher_ref}</div>}{e.recorded_by && <div className="text-[10px] text-slate-500">by {e.recorded_by.full_name} · {e.recorded_by.role}</div>}</Td><Td className="tnum text-right">{fmtINR(e.amount)}</Td></tr>)}</tbody></Table>
            </CardContent>
          </Card>
          {(p.fund_requests.length > 0 || p.can_request_funds) && <FundsCard projectId={p.id} requests={p.fund_requests} canRequest={p.can_request_funds} />}
          {p.latitude != null && p.longitude != null && <Card><CardHeader><CardTitle>Location</CardTitle></CardHeader><CardContent><MapView picked={[p.latitude, p.longitude]} height={200} cluster={false} /></CardContent></Card>}
          {p.description && <Card><CardHeader><CardTitle>Description</CardTitle></CardHeader><CardContent className="text-sm text-slate-700">{p.description}</CardContent></Card>}
        </div>
      </div>
    </div>
  );
}

function ProgressUpdate({ id, current, onDone }: { id: string; current: number; onDone: (p: Detail) => void }) {
  const [open, setOpen] = useState(false);
  const [pct, setPct] = useState(current);
  const [note, setNote] = useState("");
  const [pub, setPub] = useState(false);
  const m = useMutation({
    mutationFn: () => api<Detail>(`/projects/${id}/updates`, { method: "POST", body: { progress_percent: pct, note, is_public: pub } }),
    onSuccess: (p) => { onDone(p); toast.success("Progress recorded"); setOpen(false); setNote(""); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={() => { setPct(current); setOpen(true); }}><Plus />Progress update</Button>
      <DialogContent title="Record progress" description="Physical progress as verified on site.">
        <Field label={`Progress: ${pct}%`} htmlFor="pu-p"><input id="pu-p" type="range" min={0} max={100} value={pct} onChange={(e) => setPct(Number(e.target.value))} className="w-full accent-brand-600" /></Field>
        <Field label="Note" htmlFor="pu-n"><Textarea id="pu-n" rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={pub} onChange={(e) => setPub(e.target.checked)} />Show this update on the public transparency portal</label>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={note.trim().length < 5} loading={m.isPending} onClick={() => m.mutate()}>Save</Button></div>
      </DialogContent>
    </Dialog>
  );
}

function Expenditure({ id, onDone }: { id: string; onDone: (p: Detail) => void }) {
  const [open, setOpen] = useState(false);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const [f, setF] = useState({ amount: "", spent_on: today, description: "", voucher_ref: "" });
  const m = useMutation({
    mutationFn: () => api<Detail>(`/projects/${id}/expenditures`, { method: "POST", body: { ...f, voucher_ref: f.voucher_ref || null } }),
    onSuccess: (p) => { onDone(p); toast.success("Expenditure recorded"); setOpen(false); setF({ amount: "", spent_on: today, description: "", voucher_ref: "" }); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button variant="outline" onClick={() => setOpen(true)}><IndianRupee />Expenditure</Button>
      <DialogContent title="Record expenditure" description="Enter amounts only from approved bills or vouchers. Spending cannot exceed the sanctioned funds; request more from the Mayor if needed.">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Amount (₹)" htmlFor="ex-a"><Input id="ex-a" type="number" min={1} value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
          <Field label="Date" htmlFor="ex-d"><Input id="ex-d" type="date" max={today} value={f.spent_on} onChange={(e) => setF({ ...f, spent_on: e.target.value })} /></Field>
        </div>
        <Field label="Description" htmlFor="ex-de"><Input id="ex-de" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} placeholder="e.g. Running bill 3" /></Field>
        <Field label="Voucher reference" htmlFor="ex-v" optional><Input id="ex-v" value={f.voucher_ref} onChange={(e) => setF({ ...f, voucher_ref: e.target.value })} /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!(Number(f.amount) > 0) || f.description.length < 3} loading={m.isPending} onClick={() => m.mutate()}>Save</Button></div>
      </DialogContent>
    </Dialog>
  );
}
