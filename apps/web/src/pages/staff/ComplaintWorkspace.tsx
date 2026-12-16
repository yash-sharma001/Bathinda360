import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft, BellRing, Ban, Bot, CheckCircle2, Copy, Hourglass, Lock, MapPin, MessageSquare, Navigation, Phone, Play, RotateCcw, Send, ShieldCheck, Sparkles, User, UserPlus, Wand2, Wrench, Zap,
} from "lucide-react";
import { MapView } from "@/components/MapView";
import { ConfirmCompletion, EvidenceGallery, PhotoUpload, Timeline, WorkflowTracker } from "@/components/complaint";
import { DemoTag, PriorityBadge, SlaIndicator, StatusBadge } from "@/components/domain";
import {
  Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, ErrorState, Field, Label, Select, Skeleton, Textarea,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Category, ComplaintDetail, Department, Duplicate, OfficerBoardRow, Priority } from "@/lib/types";
import { cn, fmtDateTime, relTime } from "@/lib/utils";

const DUTY_LABEL: Record<string, string> = { ON_DUTY: "On duty", OFF_DUTY: "Off duty", ON_LEAVE: "On leave" };

function useAct(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown; ok?: string }) => api<ComplaintDetail>(`/complaints/${id}/${path}`, { method: "POST", body }),
    onSuccess: (c, v) => {
      qc.setQueryData(["complaint", id], c);
      qc.invalidateQueries({ queryKey: ["complaints"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["officer-board"] });
      if (v.ok) toast.success(v.ok);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Action failed"),
  });
}

export default function ComplaintWorkspace() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["complaint", id], queryFn: () => api<ComplaintDetail>(`/complaints/${id}`) });
  const c = q.data;

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  if (!c) return <div className="space-y-4"><Skeleton className="h-16" /><div className="grid gap-4 lg:grid-cols-3"><Skeleton className="h-96 lg:col-span-2" /><Skeleton className="h-96" /></div></div>;
  const can = (a: string) => c.allowed_actions.includes(a);
  const readOnly = c.allowed_actions.filter((a) => a !== "comment_internal").length === 0;

  return (
    <div>
      <Link to="/app/complaints" className="mb-3 inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-navy-900"><ArrowLeft className="size-4" />Back to queue</Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-medium text-brand-700">{c.reference_no}</span>
            <StatusBadge status={c.status} />
            <PriorityBadge priority={c.priority} />
            {c.authority !== "MC" && <Badge tone="warning">Authority: {c.authority}</Badge>}
            {c.escalation_level > 0 && <Badge tone="critical">Escalated L{c.escalation_level}</Badge>}
            {c.is_demo && <DemoTag />}
          </div>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-tight text-navy-950">{c.title}</h1>
          <p className="mt-1 text-sm text-slate-500">
            Filed {fmtDateTime(c.created_at)} · {c.ward ? `Ward ${c.ward.number} – ${c.ward.name}` : "Ward not identified"} · Source: {c.source}
          </p>
        </div>
        <div className="text-right">
          <div className="text-xs text-slate-500">SLA</div>
          <SlaIndicator due={c.sla_due_at} overdue={c.is_overdue} done={["RESOLVED", "CLOSED", "REJECTED"].includes(c.status)} />
          {c.sla_due_at && <div className="mt-0.5 text-xs text-slate-400">due {fmtDateTime(c.sla_due_at)}</div>}
        </div>
      </div>

      {readOnly && user && ["MAYOR", "AUDITOR"].includes(user.role.code) && (
        <Callout tone="slate" icon={Lock} className="mb-4">You have read-only oversight access. Operational actions are taken by the Commissioner, department heads and field officers.</Callout>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {can("confirm_completion") && <ConfirmCompletion c={c} audience={user?.role.code === "COUNCILLOR" ? "councillor" : "commissioner"} />}
          <CitizenAndLocation c={c} />
          <ActionPanel c={c} can={can} />
          <Card>
            <CardHeader><CardTitle>Complaint details</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{c.description}</p>
              <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                <Info label="Category">{c.category?.name ?? <span className="text-slate-400">Pending review</span>}</Info>
                <Info label="Department">{c.department?.name ?? "—"}</Info>
                <Info label="Address">{c.address_text ?? "—"}</Info>
                <Info label="Landmark">{c.landmark ?? "—"}</Info>
                <Info label="Assigned to">{c.current_assignee ? `${c.current_assignee.full_name}${c.current_assignee.designation ? ` · ${c.current_assignee.designation}` : ""}` : "Unassigned"}</Info>
                <Info label="External reference">{c.external_ref ?? "—"}</Info>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Evidence</CardTitle>
              <div className="flex gap-2">
                {can("progress") && <PhotoUpload complaintId={c.id} kind="PROGRESS" label="Progress photo" />}
                {can("upload_resolution_evidence") && <PhotoUpload complaintId={c.id} kind="RESOLUTION_EVIDENCE" label="Resolution photo" />}
              </div>
            </CardHeader>
            <CardContent>
              {c.attachments.length ? <EvidenceGallery items={c.attachments} showAnalysis /> : <p className="text-sm text-slate-500">No photos attached yet.</p>}
            </CardContent>
          </Card>
          <Comments c={c} />
        </div>
        <div className="space-y-5">
          <AiPanel c={c} />
          {c.latitude != null && c.longitude != null && (
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-1.5"><MapPin className="size-4" />Location</CardTitle></CardHeader>
              <CardContent><MapView picked={[c.latitude, c.longitude]} cluster={false} height={220} /></CardContent>
            </Card>
          )}
          <Card>
            <CardHeader><CardTitle>Service timeline</CardTitle></CardHeader>
            <CardContent>
              <WorkflowTracker c={c} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Activity log</CardTitle></CardHeader>
            <CardContent><Timeline items={c.history} /></CardContent>
          </Card>
          {c.assignments.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Assignment history</CardTitle></CardHeader>
              <CardContent className="space-y-3">
                {c.assignments.map((a) => (
                  <div key={a.id} className="text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{a.assignee.full_name}</span>
                      {a.is_active && <Badge tone="info">Active</Badge>}
                      {a.method === "AUTO" && <Badge tone="accent"><Zap className="size-3" />Automatic</Badge>}
                    </div>
                    <div className="text-xs text-slate-500">
                      {a.method === "AUTO" ? "by the system" : `by ${a.assigned_by?.full_name ?? "—"}`} · {relTime(a.created_at)}{a.note ? ` · “${a.note}”` : ""}
                    </div>
                    {a.reason && <div className="mt-0.5 text-xs text-slate-600">Why: {a.reason}</div>}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
          {c.feedback && (
            <Card>
              <CardHeader><CardTitle>Citizen feedback</CardTitle></CardHeader>
              <CardContent className="text-sm">
                <div className="font-medium">{"★".repeat(c.feedback.rating)}<span className="text-slate-300">{"★".repeat(5 - c.feedback.rating)}</span> · {c.feedback.satisfied ? "Satisfied" : "Not satisfied"}</div>
                {c.feedback.comment && <p className="mt-1 text-slate-600">“{c.feedback.comment}”</p>}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function Info({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt className="text-xs font-medium text-slate-500">{label}</dt><dd className="mt-0.5 text-slate-800">{children}</dd></div>;
}

/* ---------------------------------------------------------------- actions */

function ActionPanel({ c, can }: { c: ComplaintDetail; can: (a: string) => boolean }) {
  const act = useAct(c.id);
  const [dialog, setDialog] = useState<null | "reject" | "duplicate" | "send_back" | "progress" | "submit">(null);
  const any = ["triage", "assign", "auto_assign", "start", "progress", "submit_resolution", "send_back", "request_confirmation", "reject"].some(can);
  const waiting = c.workflow?.waiting_for_officer;
  if (!any && !waiting) return null;
  // Proof must be newer than the start of work, or than the last "not fixed" send-back.
  const since = Math.max(
    c.workflow?.work_started_at ? new Date(c.workflow.work_started_at).getTime() : 0,
    ...c.history.filter((h) => h.from_status === "PENDING_APPROVAL" && h.to_status === "IN_PROGRESS").map((h) => new Date(h.created_at).getTime()),
  );
  const hasResolutionPhoto = c.attachments.some((a) => a.kind === "RESOLUTION_EVIDENCE" && new Date(a.created_at).getTime() >= since);

  return (
    <Card className="border-brand-200 ring-1 ring-brand-100">
      <CardHeader><CardTitle className="flex items-center gap-2"><Wrench className="size-4 text-brand-600" />Next steps</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {waiting && (
          <Callout tone="warning" icon={Hourglass}>
            <span className="font-medium">Waiting for an available officer.</span> {waiting} The system assigns it as soon as an officer of {c.department?.name ?? "the department"} is on duty with capacity.
          </Callout>
        )}
        {can("triage") && <TriagePanel c={c} />}
        {can("auto_assign") && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-4">
            <div className="text-sm"><div className="font-medium">Assign automatically</div><div className="text-slate-500">Picks the on-duty officer with capacity, preferring this ward and the lightest workload.</div></div>
            <Button variant="outline" loading={act.isPending} onClick={() => act.mutate({ path: "auto-assign", body: {}, ok: "Assigned automatically" })}><Wand2 />Assign best available officer</Button>
          </div>
        )}
        {can("assign") && <AssignPanel c={c} />}
        {can("start") && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-4">
            <div className="text-sm"><div className="font-medium">You have been assigned this complaint.</div><div className="text-slate-500">Start work when you are on site or have begun the job{c.workflow?.start_due_at ? ` — start by ${fmtDateTime(c.workflow.start_due_at)}` : ""}.</div></div>
            <Button loading={act.isPending} onClick={() => act.mutate({ path: "start", body: {}, ok: "Work started" })}><Play />Start work</Button>
          </div>
        )}
        {can("submit_resolution") && (
          <div className="space-y-3 rounded-lg bg-slate-50 p-4">
            <div className="text-sm text-slate-600">Post progress updates as you go. When the job is done, upload an <b>after-work photo</b> as proof and mark the work done. The citizen or ward councillor then confirms it — it is not closed until they do.</div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={() => setDialog("progress")}><MessageSquare />Add progress update</Button>
              <PhotoUpload complaintId={c.id} kind="RESOLUTION_EVIDENCE" label="Upload after-work photo" />
              <Button onClick={() => setDialog("submit")} disabled={!hasResolutionPhoto} title={hasResolutionPhoto ? undefined : "Upload an after-work photo first"}><Send />Mark work done</Button>
            </div>
            {!hasResolutionPhoto && <p className="text-xs text-slate-500">Proof is mandatory: upload an after-work photo taken {(c.workflow?.rework_count ?? 0) > 0 ? "after the rework" : "after starting the job"}.</p>}
          </div>
        )}
        {can("request_confirmation") && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-4">
            <div className="text-sm">
              <div className="font-medium">Work marked done — waiting for confirmation.</div>
              <div className="text-slate-500">
                {confirmerText(c)} {c.workflow?.confirm_reminders ? `Reminded ${c.workflow.confirm_reminders} time(s).` : ""}
              </div>
            </div>
            <Button variant="outline" loading={act.isPending} onClick={() => act.mutate({ path: "request-confirmation", body: {}, ok: "Reminder sent" })}><BellRing />Ask for confirmation</Button>
          </div>
        )}
        {can("send_back") && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-4">
            <div className="text-sm"><div className="font-medium">Work marked done by the field officer.</div><div className="text-slate-500">{confirmerText(c)} If the proof is not good enough, send it back for rework.</div></div>
            <Button variant="outline" onClick={() => setDialog("send_back")}><RotateCcw />Send back for rework</Button>
          </div>
        )}
        {(can("reject") || can("mark_duplicate")) && (
          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
            {can("mark_duplicate") && <Button size="sm" variant="ghost" onClick={() => setDialog("duplicate")}><Copy />Mark as duplicate</Button>}
            {can("reject") && <Button size="sm" variant="ghost" className="text-red-700" onClick={() => setDialog("reject")}><Ban />{c.authority === "BDA" ? "Redirect to BDA" : "Reject"}</Button>}
          </div>
        )}
      </CardContent>
      <NoteDialog open={dialog === "progress"} onClose={() => setDialog(null)} title="Progress update" description="Visible to the citizen on their complaint timeline." label="Update" pending={act.isPending}
        onSubmit={(note) => act.mutateAsync({ path: "progress", body: { note }, ok: "Progress posted" })} />
      <NoteDialog open={dialog === "submit"} onClose={() => setDialog(null)} title="Mark work done" description="Describe the work done. The citizen or ward councillor will be asked to confirm it; it is not closed until they do." label="Work summary" pending={act.isPending}
        onSubmit={(note) => act.mutateAsync({ path: "submit-resolution", body: { note }, ok: "Marked done — confirmation requested" })} />
      <NoteDialog open={dialog === "send_back"} onClose={() => setDialog(null)} title="Send back for rework" description="Explain what is still needed. The same officer gets it back and must upload a new after-work photo." label="Reason" pending={act.isPending}
        onSubmit={(note) => act.mutateAsync({ path: "review", body: { approve: false, note }, ok: "Sent back" })} />
      <NoteDialog open={dialog === "reject"} onClose={() => setDialog(null)} title={c.authority === "BDA" ? "Redirect to Bathinda Development Authority" : "Reject complaint"}
        description={c.authority === "BDA" ? "This falls under BDA. The citizen will be told to use BDA's grievance channel." : "The citizen will see this reason."} label="Reason" pending={act.isPending}
        defaultValue={c.authority === "BDA" ? "This location/issue falls under Bathinda Development Authority. Please lodge it with BDA's grievance service." : ""}
        onSubmit={(reason) => act.mutateAsync({ path: "reject", body: { reason }, ok: "Complaint closed with reason" })} />
      <DuplicateDialog c={c} open={dialog === "duplicate"} onClose={() => setDialog(null)} />
    </Card>
  );
}

function TriagePanel({ c }: { c: ComplaintDetail }) {
  const act = useAct(c.id);
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api<Category[]>("/complaint-categories") });
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments") });
  const ai = c.ai_suggestion;
  const [categoryId, setCategoryId] = useState("");
  const [priority, setPriority] = useState<Priority>(c.priority);
  const [deptId, setDeptId] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => {
    if (!cats.data || categoryId) return;
    const pre = c.category?.id ?? cats.data.find((x) => x.code === ai?.category_code)?.id ?? "";
    setCategoryId(pre);
    if (!c.category && ai?.priority) setPriority(ai.priority);
  }, [cats.data, c.category, ai, categoryId]);
  const cat = cats.data?.find((x) => x.id === categoryId);
  const fromAi = !!ai && cat?.code === ai.category_code;
  const reviewed = !!c.triaged_at;

  return (
    <div className="rounded-lg bg-slate-50 p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="text-sm font-medium">{reviewed ? "Re-classify" : "Review classification"}</div>
        {!reviewed && ai && <Badge tone="info"><Sparkles className="size-3" />Pre-filled from {ai.provider === "rules" ? "rule-based" : "AI"} suggestion</Badge>}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Category" htmlFor="tri-cat">
          <Select id="tri-cat" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
            <option value="">Select…</option>
            {cats.data?.map((x) => <option key={x.id} value={x.id}>{x.name}{x.authority !== "MC" ? ` (${x.authority})` : ""}</option>)}
          </Select>
        </Field>
        <Field label="Priority" htmlFor="tri-pri">
          <Select id="tri-pri" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
            {["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((p) => <option key={p} value={p}>{p.charAt(0) + p.slice(1).toLowerCase()}</option>)}
          </Select>
        </Field>
        <Field label="Department" htmlFor="tri-dept" optional hint={cat?.department ? `Default: ${cat.department.name}` : undefined}>
          <Select id="tri-dept" value={deptId} onChange={(e) => setDeptId(e.target.value)}>
            <option value="">Category default</option>
            {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
        </Field>
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <div className="min-w-60 flex-1"><Label htmlFor="tri-note" className="sr-only">Note</Label><Textarea id="tri-note" rows={1} placeholder="Internal note (optional)" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <Button disabled={!categoryId} loading={act.isPending}
          onClick={() => act.mutate({ path: "triage", body: { category_id: categoryId, priority, department_id: deptId || null, note: note || (fromAi ? "AI suggestion accepted" : "Classified manually") }, ok: fromAi ? "AI suggestion confirmed" : "Classification saved" })}>
          <CheckCircle2 />{fromAi && !reviewed ? "Confirm suggestion" : "Save classification"}
        </Button>
      </div>
      {cat?.authority === "BDA" && <p className="mt-2 text-xs text-amber-800">This category belongs to BDA, a separate authority. After saving, use “Redirect to BDA”.</p>}
    </div>
  );
}

function AssignPanel({ c }: { c: ComplaintDetail }) {
  const act = useAct(c.id);
  const deptId = c.department?.id;
  const officers = useQuery({
    queryKey: ["officer-board", deptId],
    queryFn: () => api<OfficerBoardRow[]>(`/departments/${deptId}/officers`),
    enabled: !!deptId,
  });
  const [assignee, setAssignee] = useState("");
  const [note, setNote] = useState("");
  const active = (officers.data ?? []).filter((u) => u.id !== c.current_assignee?.id)
    .sort((a, b) => Number(b.available) - Number(a.available) || a.open_jobs - b.open_jobs);
  const label = (u: OfficerBoardRow) => `${u.full_name} · ${DUTY_LABEL[u.duty_status] ?? u.duty_status} · ${u.open_jobs}/${u.capacity} jobs${u.ward && c.ward && u.ward.id === c.ward.id ? " · this ward" : ""}`;
  return (
    <div className="rounded-lg bg-slate-50 p-4">
      <div className="mb-3 text-sm font-medium">{c.current_assignee ? `Reassign (currently ${c.current_assignee.full_name})` : "Assign a field officer"}</div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 flex-1">
          <Label htmlFor="asg">Field officer — {c.department?.name ?? "department"}</Label>
          <Select id="asg" value={assignee} onChange={(e) => setAssignee(e.target.value)} className="mt-1.5">
            <option value="">{officers.isLoading ? "Loading…" : active.length ? "Select officer…" : "No other officers in this department"}</option>
            {active.map((u) => <option key={u.id} value={u.id}>{label(u)}</option>)}
          </Select>
        </div>
        <div className="min-w-56 flex-1"><Label htmlFor="asg-note">Instruction</Label><Textarea id="asg-note" rows={1} className="mt-1.5" placeholder="Optional instruction to the officer" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <Button disabled={!assignee} loading={act.isPending}
          onClick={() => act.mutate({ path: "assign", body: { assignee_id: assignee, note: note || null }, ok: "Assigned — officer notified" }, { onSuccess: () => { setAssignee(""); setNote(""); } })}>
          <UserPlus />Assign
        </Button>
      </div>
    </div>
  );
}

function confirmerText(c: ComplaintDetail) {
  const f = c.workflow?.confirmers;
  if (!f) return "";
  const who = [f.citizen ? "the citizen" : null, f.councillors.length ? `the ward councillor (${f.councillors.join(", ")})` : null, f.commissioner_fallback ? "the Commissioner (no councillor for this ward)" : null].filter(Boolean);
  return who.length ? `Confirmation from ${who.join(" or ")} closes it.` : "";
}

function NoteDialog({ open, onClose, title, description, label, onSubmit, pending, defaultValue = "" }: {
  open: boolean; onClose: () => void; title: string; description: string; label: string; onSubmit: (note: string) => Promise<unknown>; pending: boolean; defaultValue?: string;
}) {
  const [v, setV] = useState(defaultValue);
  useEffect(() => { if (open) setV(defaultValue); }, [open, defaultValue]);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={title} description={description}>
        <Field label={label} htmlFor="note-dlg"><Textarea id="note-dlg" rows={4} value={v} onChange={(e) => setV(e.target.value)} autoFocus /></Field>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={v.trim().length < 5} loading={pending} onClick={async () => { try { await onSubmit(v.trim()); onClose(); } catch { /* toast shown */ } }}>Confirm</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function DuplicateDialog({ c, open, onClose }: { c: ComplaintDetail; open: boolean; onClose: () => void }) {
  const act = useAct(c.id);
  const dups = useQuery({ queryKey: ["duplicates", c.id], queryFn: () => api<Duplicate[]>(`/complaints/${c.id}/duplicates`), enabled: open });
  const [sel, setSel] = useState("");
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="Mark as duplicate" description="Link this complaint to the original. The citizen will be told which complaint is tracking the issue.">
        {dups.isLoading && <Skeleton className="h-24" />}
        {dups.data && dups.data.length === 0 && <p className="text-sm text-slate-500">No likely duplicates found nearby in the last 30 days.</p>}
        <div className="space-y-2">
          {dups.data?.map((d) => (
            <label key={d.complaint_id} className={cn("flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm", sel === d.complaint_id ? "border-brand-500 bg-brand-50" : "border-slate-200")}>
              <input type="radio" name="dup" className="mt-1" checked={sel === d.complaint_id} onChange={() => setSel(d.complaint_id)} />
              <div><div className="font-medium">{d.title}</div>
                <div className="text-xs text-slate-500">{d.reference_no} · {d.status} · {Math.round(d.text_similarity * 100)}% text match{d.distance_m != null ? ` · ${Math.round(d.distance_m)} m away` : ""}</div></div>
            </label>
          ))}
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={!sel} loading={act.isPending} onClick={() => act.mutate({ path: "mark-duplicate", body: { original_id: sel }, ok: "Marked as duplicate" }, { onSuccess: onClose })}>Link as duplicate</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ---------------------------------------------------------------- AI */

function AiPanel({ c }: { c: ComplaintDetail }) {
  const ai = c.ai_suggestion;
  if (!ai) return null;
  const pct = Math.round(ai.confidence * 100);
  const agrees = c.category && c.category.code === ai.category_code;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-1.5"><Bot className="size-4 text-brand-600" />Complaint intelligence</CardTitle>
        <Badge tone="slate">Advisory</Badge>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div>
          <div className="text-xs text-slate-500">Suggested category</div>
          <div className="font-medium">{ai.suggested_category_name ?? ai.category_code?.replace(/_/g, " ") ?? "No match"}</div>
          <div className="mt-1.5 flex items-center gap-2">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${pct}%` }} /></div>
            <span className="tnum text-xs text-slate-600">{pct}% confidence</span>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div><div className="text-slate-500">Priority</div><PriorityBadge priority={ai.priority} /></div>
          <div><div className="text-slate-500">Department</div><div className="font-medium">{ai.department_code?.replace(/_/g, " ").toLowerCase() ?? "—"}</div></div>
        </div>
        {ai.summary && <div><div className="text-xs text-slate-500">Summary</div><p className="text-slate-700">{ai.summary}</p></div>}
        {ai.reasons.length > 0 && <ul className="list-disc space-y-0.5 pl-4 text-xs text-slate-600">{ai.reasons.slice(0, 4).map((r, i) => <li key={i}>{r}</li>)}</ul>}
        {c.triaged_at && (
          <div className={cn("rounded-md px-2.5 py-1.5 text-xs", agrees ? "bg-emerald-50 text-good-text" : "bg-amber-50 text-amber-900")}>
            {agrees ? "Officer confirmed this suggestion." : "Officer chose a different classification."}
          </div>
        )}
        <div className="border-t border-slate-100 pt-2 text-[11px] text-slate-400">
          {ai.provider === "rules" ? "Deterministic rule-based classifier" : `Provider: ${ai.provider}`} · {ai.model}
          {ai.fallback_reason && <> · fell back to rules ({ai.fallback_reason})</>}
          <br />Suggestions never change a complaint without an officer’s review.
        </div>
      </CardContent>
    </Card>
  );
}

/* ---------------------------------------------------------------- comments */

function Comments({ c }: { c: ComplaintDetail }) {
  const act = useAct(c.id);
  const [body, setBody] = useState("");
  const canComment = c.allowed_actions.includes("comment_internal");
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-1.5"><Lock className="size-3.5 text-slate-400" />Internal remarks</CardTitle><span className="text-xs text-slate-400">Not visible to the citizen</span></CardHeader>
      <CardContent className="space-y-3">
        {c.comments.length === 0 && <p className="text-sm text-slate-500">No remarks yet.</p>}
        {c.comments.map((m) => (
          <div key={m.id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <div className="flex justify-between text-xs text-slate-500"><span className="font-medium text-slate-700">{m.author.full_name}</span><span>{relTime(m.created_at)}</span></div>
            <p className="mt-0.5 whitespace-pre-wrap text-slate-700">{m.body}</p>
          </div>
        ))}
        {canComment && (
          <div className="flex gap-2">
            <Textarea rows={2} placeholder="Add an internal remark…" value={body} onChange={(e) => setBody(e.target.value)} aria-label="Internal remark" />
            <Button className="self-end" disabled={!body.trim()} loading={act.isPending}
              onClick={() => act.mutate({ path: "comments", body: { body: body.trim(), internal: true } }, { onSuccess: () => setBody("") })}>Post</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Who reported it and where to go: shown at the top of the ticket. */
function CitizenAndLocation({ c }: { c: ComplaintDetail }) {
  const hasPin = c.latitude != null && c.longitude != null;
  const directions = hasPin ? `https://www.google.com/maps/dir/?api=1&destination=${c.latitude},${c.longitude}` : null;
  return (
    <Card data-testid="citizen-location">
      <CardContent className="grid gap-4 p-5 sm:grid-cols-2">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Reported by</div>
          {c.citizen ? (<>
            <div className="mt-1 flex items-center gap-1.5 font-semibold text-navy-900"><User className="size-4 text-brand-600" />{c.citizen.full_name}</div>
            {c.citizen.phone && <a href={`tel:${c.citizen.phone}`} className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"><Phone className="size-3.5" />Call {c.citizen.phone}</a>}
            <p className="mt-1.5 text-[11px] text-slate-400">Access is logged. Use only to resolve this complaint.</p>
          </>) : (
            <div className="mt-1 flex items-center gap-1.5 text-sm text-slate-500"><ShieldCheck className="size-4" />Citizen contact details are hidden for your role.</div>
          )}
        </div>
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Location</div>
          <div className="mt-1 flex items-start gap-1.5 text-sm text-navy-900"><MapPin className="mt-0.5 size-4 shrink-0 text-brand-600" />
            <span>{c.address_text ?? (hasPin ? "Pinned on the map" : "No address given")}{c.landmark && <span className="text-slate-500"> · near {c.landmark}</span>}
              <span className="block text-xs text-slate-500">{c.ward ? `Ward ${c.ward.number} – ${c.ward.name}` : "Ward not identified"}{hasPin ? ` · ${c.latitude!.toFixed(5)}, ${c.longitude!.toFixed(5)}` : ""}</span>
            </span>
          </div>
          {directions && <a href={directions} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 rounded-lg border border-brand-300 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-800 hover:bg-brand-100"><Navigation className="size-3.5" />Get directions</a>}
        </div>
      </CardContent>
    </Card>
  );
}
