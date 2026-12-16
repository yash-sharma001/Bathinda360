import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useState } from "react";
import { BadgeCheck, Coffee, Copy, Palmtree, Pencil, Power, UserPlus, Zap } from "lucide-react";
import { Meter } from "@/components/dashboard";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, Select, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ComplaintListItem, DutyStatus, OfficerBoardRow, Page, WardRef } from "@/lib/types";
import { cn, relTime } from "@/lib/utils";

export const DUTY: Record<DutyStatus, { label: string; tone: "good" | "slate" | "warning"; icon: typeof Power }> = {
  ON_DUTY: { label: "On duty", tone: "good", icon: Power },
  OFF_DUTY: { label: "Off duty", tone: "slate", icon: Coffee },
  ON_LEAVE: { label: "On leave", tone: "warning", icon: Palmtree },
};

function useSetDuty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: DutyStatus }) =>
      api<{ duty_status: DutyStatus; requeued: number; auto_assigned: number }>(`/users/${id}/duty`, { method: "PUT", body: { duty_status: status } }),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ["officer-board"] });
      void qc.invalidateQueries({ queryKey: ["complaints"] });
      void qc.invalidateQueries({ queryKey: ["team-workload"] });
      const extra = [r.requeued ? `${r.requeued} not-started job(s) returned to the queue for reassignment` : "", r.auto_assigned ? `${r.auto_assigned} waiting job(s) assigned` : ""].filter(Boolean).join(" · ");
      toast.success(`Now ${DUTY[r.duty_status].label.toLowerCase()}${extra ? ` — ${extra}` : ""}`);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not change duty status"),
  });
}

/** Field officer's own on/off-duty switch. Auto-assignment only gives work to officers who are on duty. */
export function DutyToggle() {
  const { user, refreshMe } = useAuth();
  const m = useSetDuty();
  if (!user) return null;
  const status = (user.duty_status ?? "ON_DUTY") as DutyStatus;
  const on = status === "ON_DUTY";
  const next: DutyStatus = on ? "OFF_DUTY" : "ON_DUTY";
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-white/[0.06] px-3 py-2.5" data-testid="duty-toggle">
      <span className={cn("size-2.5 rounded-full", on ? "bg-emerald-400 shadow-[0_0_0_4px_rgba(52,211,153,0.2)]" : status === "ON_LEAVE" ? "bg-amber-400" : "bg-slate-400")} />
      <div className="text-sm">
        <div className="font-medium">{DUTY[status].label}</div>
        <div className="text-xs text-navy-200">{on ? "New jobs are assigned to you automatically." : status === "ON_LEAVE" ? "Set by your department head. No new jobs." : "You will not get new jobs."}</div>
      </div>
      {status !== "ON_LEAVE" && (
        <Button size="sm" variant={on ? "outline" : "default"} className={on ? "border-white/20 bg-transparent text-white hover:bg-white/10" : ""} loading={m.isPending}
          onClick={() => m.mutate({ id: user.id, status: next }, { onSuccess: () => void refreshMe() })}>
          {on ? "Go off duty" : "Go on duty"}
        </Button>
      )}
    </div>
  );
}

/** Department head view: who is available for auto-assignment, with duty/leave controls. */
export function OfficerAvailability({ departmentId, canManage }: { departmentId: string; canManage: boolean }) {
  const q = useQuery({ queryKey: ["officer-board", departmentId, canManage], queryFn: () => api<OfficerBoardRow[]>(`/departments/${departmentId}/officers`, { query: { include_inactive: canManage } }), refetchInterval: 60_000 });
  const m = useSetDuty();
  const all = q.data ?? [];
  const rows = all.filter((r) => r.is_active !== false);
  const inactive = all.filter((r) => r.is_active === false);
  const available = rows.filter((r) => r.available).length;
  return (
    <Card data-testid="officer-availability">
      <CardHeader>
        <div className="flex items-center gap-2"><Zap className="size-4 text-brand-600" /><CardTitle>Availability &amp; auto-assignment</CardTitle></div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-500">{q.data ? `${available} of ${rows.length} officers can take new jobs` : ""}</span>
          {canManage && <OfficerDialog departmentId={departmentId} />}
        </div>
      </CardHeader>
      <CardContent className="px-0">
        <p className="px-5 pb-3 text-xs text-slate-500">
          New complaints go automatically to an on-duty officer below capacity — preferring the complaint's ward, then the lightest workload.
          Putting an officer off duty or on leave returns their not-started jobs to the queue for reassignment.
        </p>
        {!q.data ? <div className="px-5"><Skeleton className="h-40" /></div> : rows.length === 0 ? <p className="px-5 text-sm text-slate-500">No field officers in this department.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[11px] uppercase tracking-wide text-slate-500">
              <th className="px-5 py-1.5 font-semibold">Officer</th><th className="px-2 py-1.5 font-semibold">Home ward</th>
              <th className="px-2 py-1.5 font-semibold">Load</th><th className="px-2 py-1.5 font-semibold">Status</th><th className="px-5 py-1.5 font-semibold">{canManage ? "Change" : ""}</th>
            </tr></thead>
            <tbody>
              {rows.map((o) => (
                <tr key={o.id} className="border-t border-slate-100">
                  <td className="px-5 py-2.5"><div className="font-medium text-navy-900">{o.full_name}</div><div className="text-[11px] text-slate-400">{o.designation ?? ""}{o.duty_updated_at ? ` · status changed ${relTime(o.duty_updated_at)}` : ""}</div></td>
                  <td className="px-2 py-2.5 text-slate-600">{o.ward ? `Ward ${o.ward.number}` : "—"}</td>
                  <td className="w-40 px-2 py-2.5"><div className="flex items-center gap-2"><span className="tnum w-10 text-right text-xs font-semibold">{o.open_jobs}/{o.capacity}</span><Meter value={o.open_jobs} max={o.capacity} tone={o.open_jobs >= o.capacity ? "critical" : "brand"} /></div></td>
                  <td className="px-2 py-2.5">
                    <Badge tone={DUTY[o.duty_status].tone}>{DUTY[o.duty_status].label}</Badge>
                    {o.duty_status === "ON_DUTY" && !o.available && <Badge tone="critical" className="ml-1">Full</Badge>}
                  </td>
                  <td className="px-5 py-2.5">
                    {canManage && (<div className="flex items-center gap-1">
                      <Select aria-label={`Duty status for ${o.full_name}`} value={o.duty_status} className="h-8 w-32 text-xs" disabled={m.isPending}
                        onChange={(e) => m.mutate({ id: o.id, status: e.target.value as DutyStatus })}>
                        {(Object.keys(DUTY) as DutyStatus[]).map((k) => <option key={k} value={k}>{DUTY[k].label}</option>)}
                      </Select>
                      <OfficerDialog departmentId={departmentId} officer={o} />
                    </div>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {canManage && inactive.length > 0 && (
          <div className="mt-3 border-t border-slate-100 px-5 pt-3">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Deactivated accounts</p>
            <ul className="space-y-1.5">{inactive.map((o) => (
              <li key={o.id} className="flex items-center justify-between gap-2 text-sm text-slate-500">
                <span>{o.full_name}{o.ward ? ` · Ward ${o.ward.number}` : ""}</span>
                <ReactivateButton departmentId={departmentId} id={o.id} />
              </li>))}</ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function useStaffRefresh() {
  const qc = useQueryClient();
  return () => { for (const k of ["officer-board", "team-workload", "complaints"]) void qc.invalidateQueries({ queryKey: [k] }); };
}

function ReactivateButton({ departmentId, id }: { departmentId: string; id: string }) {
  const refresh = useStaffRefresh();
  const m = useMutation({
    mutationFn: () => api(`/departments/${departmentId}/officers/${id}`, { method: "PATCH", body: { is_active: true } }),
    onSuccess: () => { toast.success("Account reactivated"); refresh(); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not reactivate"),
  });
  return <Button size="sm" variant="ghost" loading={m.isPending} onClick={() => m.mutate()}>Reactivate</Button>;
}

type StaffResult = { requeued?: number; email?: string; temporary_password?: string; auto_assigned?: number };

/** Add a field officer to the department, or edit one (home ward, designation, deactivate). */
function OfficerDialog({ departmentId, officer }: { departmentId: string; officer?: OfficerBoardRow }) {
  const refresh = useStaffRefresh();
  const [open, setOpen] = useState(false);
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<WardRef[]>("/wards"), staleTime: 3_600_000, enabled: open });
  const init = () => ({ full_name: "", email: "", phone: "", designation: officer?.designation ?? "Field Officer", ward_id: officer?.ward?.id ?? "" });
  const [f, setF] = useState(init);
  const [created, setCreated] = useState<{ email: string; temporary_password: string; auto_assigned: number } | null>(null);
  const save = useMutation({
    mutationFn: (extra?: { is_active: boolean }): Promise<StaffResult> => officer
      ? api<StaffResult>(`/departments/${departmentId}/officers/${officer.id}`, { method: "PATCH", body: extra ?? { designation: f.designation || null, ward_id: f.ward_id || null } })
      : api<StaffResult>(`/departments/${departmentId}/officers`, {
        method: "POST", body: { full_name: f.full_name, email: f.email, phone: f.phone || null, designation: f.designation || null, ward_id: f.ward_id || null } }),
    onSuccess: (r, extra) => {
      refresh();
      if (!officer) { setCreated({ email: r.email ?? "", temporary_password: r.temporary_password ?? "", auto_assigned: r.auto_assigned ?? 0 }); return; }
      const rq = r.requeued;
      toast.success(extra ? `Account deactivated${rq ? ` — ${rq} not-started job(s) reassigned` : ""}` : "Officer updated");
      setOpen(false);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  const valid = officer ? true : f.full_name.trim().length >= 2 && /.+@.+\..+/.test(f.email);
  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) { setF(init()); setCreated(null); } }}>
      {officer
        ? <Button size="icon" variant="ghost" aria-label={`Edit ${officer.full_name}`} onClick={() => setOpen(true)}><Pencil /></Button>
        : <Button size="sm" onClick={() => setOpen(true)}><UserPlus />Add field officer</Button>}
      <DialogContent title={officer ? `Edit ${officer.full_name}` : "Add a field officer"}
        description={officer ? "Change the home ward or designation, or deactivate the account. Accounts are never deleted." : "The officer joins your department on duty and starts receiving jobs automatically."}>
        {created ? (
          <div className="space-y-3 text-sm" data-testid="officer-created">
            <p>Account created for <b>{created.email}</b>.{created.auto_assigned ? ` ${created.auto_assigned} waiting complaint(s) were assigned to the team.` : ""}</p>
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3">
              <p className="text-xs font-medium text-amber-900">Temporary password — shown only once</p>
              <div className="mt-1 flex items-center justify-between gap-2">
                <code className="font-mono text-base" data-testid="temp-password">{created.temporary_password}</code>
                <Button size="sm" variant="outline" onClick={() => { void navigator.clipboard?.writeText(created.temporary_password); toast.success("Copied"); }}><Copy />Copy</Button>
              </div>
              <p className="mt-2 text-xs text-amber-900">Give it to the officer in person. They sign in at the Field officer page.</p>
            </div>
            <div className="flex justify-end"><Button onClick={() => setOpen(false)}>Done</Button></div>
          </div>
        ) : (<>
          <div className="grid gap-3">
            {!officer && <>
              <Field label="Full name" htmlFor="of-n"><Input id="of-n" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Email (sign-in)" htmlFor="of-e"><Input id="of-e" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
                <Field label="Mobile" htmlFor="of-p" optional><Input id="of-p" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
              </div>
            </>}
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Designation" htmlFor="of-d" optional><Input id="of-d" value={f.designation} onChange={(e) => setF({ ...f, designation: e.target.value })} /></Field>
              <Field label="Home ward" htmlFor="of-w" optional hint="Auto-assignment prefers complaints from this ward.">
                <Select id="of-w" value={f.ward_id} onChange={(e) => setF({ ...f, ward_id: e.target.value })}>
                  <option value="">Any ward</option>{wards.data?.map((w) => <option key={w.id} value={w.id}>Ward {w.number} – {w.name}</option>)}
                </Select>
              </Field>
            </div>
          </div>
          <div className="mt-5 flex items-center justify-between gap-2">
            {officer ? <Button variant="ghost" className="text-red-700" loading={save.isPending && !!save.variables} onClick={() => save.mutate({ is_active: false })}>Deactivate account</Button> : <span />}
            <div className="flex gap-2">
              <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
              <Button disabled={!valid} loading={save.isPending && !save.variables} onClick={() => save.mutate(undefined)}>{officer ? "Save" : "Create account"}</Button>
            </div>
          </div>
        </>)}
      </DialogContent>
    </Dialog>
  );
}

/** Councillor: complaints in their ward whose work is marked done and needs their confirmation. */
export function ConfirmationInbox() {
  const q = useQuery({
    queryKey: ["complaints", "to-confirm"],
    queryFn: () => api<Page<ComplaintListItem>>("/complaints", { query: { status: ["PENDING_APPROVAL"], sort: "sla_due_at", page_size: 50 } }),
    refetchInterval: 60_000,
  });
  const items = q.data?.items ?? [];
  if (!q.data || items.length === 0) return null;
  return (
    <Card className="mb-4 border-brand-300 bg-brand-50" data-testid="confirmation-inbox">
      <CardHeader>
        <div className="flex items-center gap-2"><BadgeCheck className="size-4 text-brand-700" /><CardTitle>Needs your confirmation ({items.length})</CardTitle></div>
        <span className="text-xs text-slate-600">Field officers have marked these done with an after-work photo. Confirm, or send back if not fixed.</span>
      </CardHeader>
      <CardContent className="px-0">
        <ul className="divide-y divide-brand-100">
          {items.slice(0, 8).map((c) => (
            <li key={c.id}>
              <Link to={`/app/complaints/${c.id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-white/60">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-navy-900">{c.title}</div>
                  <div className="text-xs text-slate-500">{c.reference_no}{c.category ? ` · ${c.category.name}` : ""}{c.confirm_requested_at ? ` · done ${relTime(c.confirm_requested_at)}` : ""}</div>
                </div>
                <span className="text-sm font-medium text-brand-700">Review →</span>
              </Link>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
