import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Pencil, Plus, Zap } from "lucide-react";
import { DemoTag } from "@/components/domain";
import { Badge, Button, Card, Dialog, DialogContent, Field, Input, Select, Skeleton, Table, Td, Textarea, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { CategoryAdmin, DepartmentAdmin, Priority } from "@/lib/types";

const err = (e: unknown) => toast.error(e instanceof ApiError ? e.message : "Something went wrong");
const PRIORITIES: Priority[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
const cap = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

function useInvalidate() {
  const qc = useQueryClient();
  return () => {
    for (const k of ["admin-departments", "admin-categories", "departments", "categories"]) void qc.invalidateQueries({ queryKey: [k] });
  };
}

/* ------------------------------------------------------------------ departments */

export function DepartmentsAdmin() {
  const q = useQuery({ queryKey: ["admin-departments"], queryFn: () => api<DepartmentAdmin[]>("/admin/departments") });
  const [edit, setEdit] = useState<DepartmentAdmin | "new" | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const rows = (q.data ?? []).filter((d) => showInactive || d.is_active);
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-3">
        <p className="max-w-2xl text-sm text-slate-600">
          Departments receive complaints through their categories. A new department gets its own queue, dashboard and figures straight away.
          Departments are never deleted — deactivate one instead, so its history stays intact.
        </p>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-sm text-slate-600"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />Show inactive</label>
          <Button onClick={() => setEdit("new")}><Plus />New department</Button>
        </div>
      </div>
      {!q.data ? <div className="p-4"><Skeleton className="h-48" /></div> : (
        <Table>
          <thead><tr><Th>Department</Th><Th>Officers on duty</Th><Th>Heads</Th><Th>Categories</Th><Th>Open complaints</Th><Th>Auto-assign</Th><Th>Max jobs / officer</Th><Th /></tr></thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.id} className={d.is_active ? "" : "opacity-60"}>
                <Td>
                  <div className="flex flex-wrap items-center gap-1.5 font-medium text-navy-900">{d.name}{d.is_demo && <DemoTag />}{!d.is_active && <Badge>Inactive</Badge>}</div>
                  <div className="text-xs text-slate-500">{[d.name_pa, d.name_hi].filter(Boolean).join(" · ") || d.code}</div>
                </Td>
                <Td className="tnum">{d.officers_on_duty} / {d.officers}</Td>
                <Td className="tnum">{d.heads || <span className="text-amber-700">none</span>}</Td>
                <Td className="tnum">{d.categories}</Td>
                <Td className="tnum">{d.open_complaints}</Td>
                <Td>{d.auto_assign ? <Badge tone="good"><Zap className="size-3" />On</Badge> : <Badge>Off — head assigns</Badge>}</Td>
                <Td className="tnum">{d.max_open_per_officer}</Td>
                <Td><Button size="sm" variant="ghost" onClick={() => setEdit(d)} aria-label={`Edit ${d.name}`}><Pencil />Edit</Button></Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {edit && <DepartmentDialog d={edit === "new" ? null : edit} onClose={() => setEdit(null)} />}
    </Card>
  );
}

function DepartmentDialog({ d, onClose }: { d: DepartmentAdmin | null; onClose: () => void }) {
  const inv = useInvalidate();
  const [f, setF] = useState({
    name: d?.name ?? "", name_pa: d?.name_pa ?? "", name_hi: d?.name_hi ?? "", description: d?.description ?? "",
    auto_assign: d?.auto_assign ?? true, max_open_per_officer: d?.max_open_per_officer ?? 12, is_active: d?.is_active ?? true,
  });
  const set = (k: keyof typeof f, v: unknown) => setF((x) => ({ ...x, [k]: v }));
  const m = useMutation({
    mutationFn: () => {
      const body = { ...f, name_pa: f.name_pa || null, name_hi: f.name_hi || null, description: f.description || null };
      if (!d) { const { is_active: _ignored, ...create } = body; void _ignored; return api("/admin/departments", { method: "POST", body: create }); }
      return api(`/admin/departments/${d.id}`, { method: "PATCH", body });
    },
    onSuccess: () => { toast.success(d ? "Department updated" : "Department created"); inv(); onClose(); },
    onError: err,
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={d ? `Edit ${d.name}` : "New department"} description="Changes take effect immediately and are recorded in the audit trail.">
        <div className="grid gap-3">
          <Field label="Name (English)" htmlFor="dn"><Input id="dn" value={f.name} onChange={(e) => set("name", e.target.value)} maxLength={150} /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name (Punjabi)" htmlFor="dpa" optional><Input id="dpa" value={f.name_pa} onChange={(e) => set("name_pa", e.target.value)} /></Field>
            <Field label="Name (Hindi)" htmlFor="dhi" optional><Input id="dhi" value={f.name_hi} onChange={(e) => set("name_hi", e.target.value)} /></Field>
          </div>
          <Field label="Description" htmlFor="dd" optional><Textarea id="dd" rows={2} value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Max open jobs per officer" htmlFor="dmax" hint="Officers at this limit get no new jobs.">
              <Input id="dmax" type="number" min={1} max={200} value={f.max_open_per_officer} onChange={(e) => set("max_open_per_officer", Number(e.target.value))} />
            </Field>
            <div className="space-y-2 pt-6 text-sm">
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.auto_assign} onChange={(e) => set("auto_assign", e.target.checked)} />Assign new complaints automatically</label>
              {d && <label className="flex items-center gap-2"><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} />Active</label>}
            </div>
          </div>
          {d && !f.is_active && d.categories > 0 && <p className="text-xs text-amber-800">Move or deactivate this department's {d.categories} active categories first — otherwise new complaints would have nowhere to go.</p>}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={f.name.trim().length < 3 || f.max_open_per_officer < 1} loading={m.isPending} onClick={() => m.mutate()}>{d ? "Save changes" : "Create department"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ complaint categories */

export function CategoriesAdmin() {
  const depts = useQuery({ queryKey: ["admin-departments"], queryFn: () => api<DepartmentAdmin[]>("/admin/departments") });
  const [dept, setDept] = useState("");
  const q = useQuery({ queryKey: ["admin-categories", dept], queryFn: () => api<CategoryAdmin[]>("/admin/complaint-categories", { query: { department_id: dept || undefined } }) });
  const [edit, setEdit] = useState<CategoryAdmin | "new" | null>(null);
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-3">
        <p className="max-w-2xl text-sm text-slate-600">
          A category decides which department receives a complaint, its deadline and default priority. The keywords drive the rule-based
          category suggestion shown to citizens and officers.
        </p>
        <div className="flex items-center gap-2">
          <Select className="w-56" value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Filter by department">
            <option value="">All departments</option>
            {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          <Button onClick={() => setEdit("new")}><Plus />New category</Button>
        </div>
      </div>
      {!q.data ? <div className="p-4"><Skeleton className="h-48" /></div> : (
        <Table>
          <thead><tr><Th>Category</Th><Th>Department</Th><Th>Priority</Th><Th>Deadline</Th><Th>Keywords</Th><Th>Open</Th><Th /></tr></thead>
          <tbody>
            {q.data.map((c) => (
              <tr key={c.id} className={c.is_active ? "" : "opacity-60"}>
                <Td>
                  <div className="flex flex-wrap items-center gap-1.5 font-medium text-navy-900">{c.name}{c.is_demo && <DemoTag />}{!c.is_active && <Badge>Inactive</Badge>}{c.authority !== "MC" && <Badge tone="warning">{c.authority}</Badge>}</div>
                  <div className="text-xs text-slate-500">{c.code}</div>
                </Td>
                <Td>{c.department_name ?? "—"}</Td>
                <Td>{cap(c.default_priority)}</Td>
                <Td className="tnum">{c.sla_hours} h</Td>
                <Td className="max-w-64"><span className="line-clamp-2 text-xs text-slate-600">{c.keywords.join(", ") || "—"}</span></Td>
                <Td className="tnum">{c.open_complaints}</Td>
                <Td><Button size="sm" variant="ghost" onClick={() => setEdit(c)} aria-label={`Edit ${c.name}`}><Pencil />Edit</Button></Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {edit && <CategoryDialog c={edit === "new" ? null : edit} depts={(depts.data ?? []).filter((d) => d.is_active)} defaultDept={dept} onClose={() => setEdit(null)} />}
    </Card>
  );
}

function CategoryDialog({ c, depts, defaultDept, onClose }: { c: CategoryAdmin | null; depts: DepartmentAdmin[]; defaultDept: string; onClose: () => void }) {
  const inv = useInvalidate();
  const [f, setF] = useState({
    name: c?.name ?? "", name_pa: c?.name_pa ?? "", name_hi: c?.name_hi ?? "", department_id: c?.department_id ?? defaultDept,
    default_priority: c?.default_priority ?? "MEDIUM", sla_hours: c?.sla_hours ?? 72, keywords: (c?.keywords ?? []).join(", "),
    authority: c?.authority ?? "MC", is_active: c?.is_active ?? true,
  });
  const set = (k: keyof typeof f, v: unknown) => setF((x) => ({ ...x, [k]: v }));
  const m = useMutation({
    mutationFn: () => {
      const body = {
        ...f, name_pa: f.name_pa || null, name_hi: f.name_hi || null,
        keywords: f.keywords.split(/[,\n]/).map((k) => k.trim()).filter(Boolean),
      };
      if (!c) { const { is_active: _ignored, ...create } = body; void _ignored; return api("/admin/complaint-categories", { method: "POST", body: create }); }
      return api(`/complaint-categories/${c.id}`, { method: "PATCH", body });
    },
    onSuccess: () => { toast.success(c ? "Category updated" : "Category created"); inv(); onClose(); },
    onError: err,
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={c ? `Edit ${c.name}` : "New complaint category"} description="Citizens see it in the report form immediately. New complaints in it go to the chosen department.">
        <div className="grid gap-3">
          <Field label="Name (English)" htmlFor="cn"><Input id="cn" value={f.name} onChange={(e) => set("name", e.target.value)} maxLength={150} /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name (Punjabi)" htmlFor="cpa" optional><Input id="cpa" value={f.name_pa} onChange={(e) => set("name_pa", e.target.value)} /></Field>
            <Field label="Name (Hindi)" htmlFor="chi" optional><Input id="chi" value={f.name_hi} onChange={(e) => set("name_hi", e.target.value)} /></Field>
          </div>
          <Field label="Department that handles it" htmlFor="cd">
            <Select id="cd" value={f.department_id} onChange={(e) => set("department_id", e.target.value)}>
              <option value="">Select…</option>
              {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
          </Field>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Default priority" htmlFor="cp">
              <Select id="cp" value={f.default_priority} onChange={(e) => set("default_priority", e.target.value)}>{PRIORITIES.map((p) => <option key={p} value={p}>{cap(p)}</option>)}</Select>
            </Field>
            <Field label="Deadline (hours)" htmlFor="cs"><Input id="cs" type="number" min={1} max={1440} value={f.sla_hours} onChange={(e) => set("sla_hours", Number(e.target.value))} /></Field>
            <Field label="Authority" htmlFor="ca" hint="BDA = separate authority">
              <Select id="ca" value={f.authority} onChange={(e) => set("authority", e.target.value)}>{["MC", "BDA", "OTHER"].map((a) => <option key={a}>{a}</option>)}</Select>
            </Field>
          </div>
          <Field label="Keywords" htmlFor="ck" hint="Comma-separated words or phrases citizens use (any language). Used for the category suggestion." optional>
            <Textarea id="ck" rows={3} value={f.keywords} onChange={(e) => set("keywords", e.target.value)} placeholder="e.g. stray dog, dog bite, ਕੁੱਤਾ, कुत्ता" />
          </Field>
          {c && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} />Active (shown to citizens)</label>}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={f.name.trim().length < 3 || !f.department_id || f.sla_hours < 1} loading={m.isPending} onClick={() => m.mutate()}>{c ? "Save changes" : "Create category"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
