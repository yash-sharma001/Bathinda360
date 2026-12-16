import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Play, Plus, Search } from "lucide-react";
import { DemoTag } from "@/components/domain";
import {
  Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, PageHeader, Select, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Th,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Category, Department, Page, Ward } from "@/lib/types";
import { relTime } from "@/lib/utils";
import { CategoriesAdmin, DepartmentsAdmin } from "./AdminRouting";

type U = { id: string; email: string; full_name: string; designation: string | null; is_active: boolean; is_demo: boolean; role: { code: string; name: string }; department: { id: string; name: string } | null; ward: { number: number } | null; last_login_at: string | null };
type Role = { code: string; name: string; description?: string; permissions: string[] };
type Rule = { id: string; name: string; level: number; hours_after_sla: number; escalate_to_role: string; is_active: boolean };
type Setting = { key: string; value: Record<string, unknown>; description: string | null; updated_at: string };

const err = (e: unknown) => toast.error(e instanceof ApiError ? e.message : "Something went wrong");

export default function Admin() {
  const { can } = useAuth();
  const tabs = [can("users:manage") && "users", can("departments:manage") && "departments", can("departments:manage") && "categories", can("sla:manage") && "sla", can("settings:manage") && "settings"].filter(Boolean) as string[];
  return (
    <div>
      <PageHeader title="Administration" subtitle="Users and roles, departments and complaint categories, SLA and escalation rules, and platform settings. Every change is audit-logged." />
      <Tabs defaultValue={tabs[0]}>
        <TabsList>
          {tabs.includes("users") && <TabsTrigger value="users">Users & roles</TabsTrigger>}
          {tabs.includes("departments") && <TabsTrigger value="departments">Departments</TabsTrigger>}
          {tabs.includes("categories") && <TabsTrigger value="categories">Complaint categories</TabsTrigger>}
          {tabs.includes("sla") && <TabsTrigger value="sla">SLA & escalation</TabsTrigger>}
          {tabs.includes("settings") && <TabsTrigger value="settings">Settings</TabsTrigger>}
        </TabsList>
        {tabs.includes("users") && <TabsContent value="users" className="mt-4"><Users /></TabsContent>}
        {tabs.includes("departments") && <TabsContent value="departments" className="mt-4"><DepartmentsAdmin /></TabsContent>}
        {tabs.includes("categories") && <TabsContent value="categories" className="mt-4"><CategoriesAdmin /></TabsContent>}
        {tabs.includes("sla") && <TabsContent value="sla" className="mt-4"><Sla /></TabsContent>}
        {tabs.includes("settings") && <TabsContent value="settings" className="mt-4"><Settings /></TabsContent>}
      </Tabs>
    </div>
  );
}

function Users() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<Role[]>("/roles") });
  const users = useQuery({ queryKey: ["users-admin", q, role, page], queryFn: () => api<Page<U>>("/users", { query: { q: q || undefined, role: role || undefined, page, page_size: 25 } }) });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => api(`/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => { toast.success("User updated"); qc.invalidateQueries({ queryKey: ["users-admin"] }); },
    onError: err,
  });
  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_340px]">
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <div className="relative min-w-56 flex-1"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
            <Input className="pl-9" placeholder="Search name or email" defaultValue={q} onKeyDown={(e) => { if (e.key === "Enter") { setQ((e.target as HTMLInputElement).value); setPage(1); } }} aria-label="Search users" /></div>
          <Select className="w-52" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} aria-label="Role"><option value="">All staff roles</option>{roles.data?.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}</Select>
          <NewUser roles={roles.data ?? []} />
        </div>
        <Table>
          <thead><tr><Th>User</Th><Th>Role</Th><Th>Department</Th><Th>Last login</Th><Th>Active</Th></tr></thead>
          <tbody>{users.data?.items.map((u) => (
            <tr key={u.id}>
              <Td><div className="font-medium">{u.full_name} {u.is_demo && <DemoTag />}</div><div className="text-xs text-slate-500">{u.email}</div></Td>
              <Td><Select className="h-8 w-48 text-xs" value={u.role.code} aria-label={`Role of ${u.full_name}`} onChange={(e) => patch.mutate({ id: u.id, body: { role_code: e.target.value } })}>
                {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}</Select></Td>
              <Td className="text-xs">{u.department?.name ?? "—"}</Td>
              <Td className="text-xs text-slate-500">{u.last_login_at ? relTime(u.last_login_at) : "never"}</Td>
              <Td><input type="checkbox" checked={u.is_active} aria-label={`Active: ${u.full_name}`} className="size-4 accent-brand-600" onChange={(e) => patch.mutate({ id: u.id, body: { is_active: e.target.checked } })} /></Td>
            </tr>))}</tbody>
        </Table>
        {users.data && users.data.total > users.data.page_size && (
          <div className="flex items-center justify-between border-t border-slate-100 p-3 text-xs text-slate-500"><span>{users.data.total} users</span>
            <div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={page * users.data.page_size >= users.data.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>
        )}
      </Card>
      <Card className="h-fit">
        <CardHeader><CardTitle>Role permissions</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-xs">
          {roles.data?.map((r) => (
            <details key={r.code} className="rounded-lg border border-slate-200 p-2.5">
              <summary className="cursor-pointer font-medium text-navy-900">{r.name} <span className="text-slate-400">({r.permissions.length})</span></summary>
              <div className="mt-2 flex flex-wrap gap-1">{r.permissions.map((p) => <Badge key={p} tone="slate" className="font-mono text-[10px] font-normal">{p}</Badge>)}</div>
            </details>
          ))}
          <p className="text-slate-500">Permissions are enforced by the API on every request. The Mayor role is read-only oversight by default.</p>
        </CardContent>
      </Card>
    </div>
  );
}

function NewUser({ roles }: { roles: Role[] }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments"), enabled: open });
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards"), enabled: open });
  const blank = { email: "", full_name: "", password: "", role_code: "FIELD_OFFICER", department_id: "", ward_id: "", designation: "" };
  const [f, setF] = useState(blank);
  const m = useMutation({
    mutationFn: () => api("/users", { method: "POST", body: { ...f, department_id: f.department_id || null, ward_id: f.ward_id || null, designation: f.designation || null } }),
    onSuccess: () => { toast.success("User created"); setOpen(false); setF(blank); qc.invalidateQueries({ queryKey: ["users-admin"] }); },
    onError: err,
  });
  const needsDept = ["DEPARTMENT_HEAD", "FIELD_OFFICER"].includes(f.role_code);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={() => setOpen(true)}><Plus />Add user</Button>
      <DialogContent title="Add staff user" description="Share the initial password through a secure channel. The user should change it at first login.">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name" htmlFor="nu-n"><Input id="nu-n" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Email" htmlFor="nu-e"><Input id="nu-e" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Role" htmlFor="nu-r"><Select id="nu-r" value={f.role_code} onChange={(e) => setF({ ...f, role_code: e.target.value })}>{roles.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}</Select></Field>
          <Field label="Initial password" htmlFor="nu-p" hint="At least 10 characters"><Input id="nu-p" type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <Field label="Department" htmlFor="nu-d" optional={!needsDept}><Select id="nu-d" value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}><option value="">None</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <Field label="Ward" htmlFor="nu-w" optional><Select id="nu-w" value={f.ward_id} onChange={(e) => setF({ ...f, ward_id: e.target.value })}><option value="">None</option>{wards.data?.map((w) => <option key={w.id} value={w.id}>{w.number}. {w.name}</option>)}</Select></Field>
        </div>
        <Field label="Designation" htmlFor="nu-de" optional><Input id="nu-de" value={f.designation} onChange={(e) => setF({ ...f, designation: e.target.value })} /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={!f.email || f.full_name.length < 2 || f.password.length < 10 || (needsDept && !f.department_id)} loading={m.isPending} onClick={() => m.mutate()}>Create</Button></div>
      </DialogContent>
    </Dialog>
  );
}

function Sla() {
  const qc = useQueryClient();
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api<Category[]>("/complaint-categories") });
  const rules = useQuery({ queryKey: ["esc-rules"], queryFn: () => api<Rule[]>("/escalation-rules") });
  const [edits, setEdits] = useState<Record<string, { sla_hours?: number; default_priority?: string }>>({});
  const saveCat = useMutation({
    mutationFn: ({ id, body }: { id: string; body: { sla_hours: number; default_priority?: string } }) => api(`/complaint-categories/${id}`, { method: "PATCH", body }),
    onSuccess: (_, v) => { toast.success("SLA saved"); setEdits((e) => { const n = { ...e }; delete n[v.id]; return n; }); qc.invalidateQueries({ queryKey: ["categories"] }); },
    onError: err,
  });
  const saveRule = useMutation({
    mutationFn: ({ id, body }: { id: string; body: { hours_after_sla: number; is_active: boolean } }) => api(`/escalation-rules/${id}`, { method: "PATCH", body }),
    onSuccess: () => { toast.success("Rule saved"); qc.invalidateQueries({ queryKey: ["esc-rules"] }); },
    onError: err,
  });
  const run = useMutation({
    mutationFn: () => api<{ escalated: number; auto_closed: number }>("/admin/escalations/run", { method: "POST" }),
    onSuccess: (r) => { toast.success(`Escalation sweep: ${r.escalated} escalated, ${r.auto_closed} auto-closed`); qc.invalidateQueries({ queryKey: ["complaints"] }); },
    onError: err,
  });
  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_380px]">
      <Card className="overflow-hidden">
        <CardHeader><CardTitle>Service levels by category</CardTitle><span className="text-xs text-slate-500">Applies to new complaints</span></CardHeader>
        <Table>
          <thead><tr><Th>Category</Th><Th>Department</Th><Th>Default priority</Th><Th>SLA (hours)</Th><Th /></tr></thead>
          <tbody>{cats.data?.map((c) => {
            const e = edits[c.id] ?? {};
            const dirty = e.sla_hours !== undefined || e.default_priority !== undefined;
            return (
              <tr key={c.id}>
                <Td className="font-medium">{c.name}{c.authority !== "MC" && <Badge tone="warning" className="ml-1.5 text-[10px]">{c.authority}</Badge>}</Td>
                <Td className="text-xs">{c.department?.name ?? "—"}</Td>
                <Td><Select className="h-8 w-28 text-xs" value={e.default_priority ?? c.default_priority} onChange={(ev) => setEdits({ ...edits, [c.id]: { ...e, default_priority: ev.target.value } })} aria-label={`Priority for ${c.name}`}>
                  {["LOW", "MEDIUM", "HIGH", "CRITICAL"].map((p) => <option key={p}>{p}</option>)}</Select></Td>
                <Td><Input type="number" min={1} max={1440} className="h-8 w-24 text-xs" value={e.sla_hours ?? c.sla_hours} aria-label={`SLA hours for ${c.name}`} onChange={(ev) => setEdits({ ...edits, [c.id]: { ...e, sla_hours: Number(ev.target.value) } })} /></Td>
                <Td>{dirty && <Button size="sm" loading={saveCat.isPending && saveCat.variables?.id === c.id} onClick={() => saveCat.mutate({ id: c.id, body: { sla_hours: e.sla_hours ?? c.sla_hours, default_priority: e.default_priority } })}>Save</Button>}</Td>
              </tr>);
          })}</tbody>
        </Table>
      </Card>
      <div className="space-y-5">
        <Card>
          <CardHeader><CardTitle>Escalation rules</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {rules.data?.map((r) => <RuleRow key={r.id} r={r} onSave={(body) => saveRule.mutate({ id: r.id, body })} pending={saveRule.isPending} />)}
            <p className="text-xs text-slate-500">The background worker applies these rules on a schedule. Escalation notifies the target role; it never changes the assignee automatically.</p>
            <Button variant="outline" loading={run.isPending} onClick={() => run.mutate()}><Play />Run escalation sweep now</Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function RuleRow({ r, onSave, pending }: { r: Rule; onSave: (b: { hours_after_sla: number; is_active: boolean }) => void; pending: boolean }) {
  const [h, setH] = useState(r.hours_after_sla);
  const [a, setA] = useState(r.is_active);
  const dirty = h !== r.hours_after_sla || a !== r.is_active;
  return (
    <div className="rounded-lg border border-slate-200 p-3 text-sm">
      <div className="flex items-center justify-between"><div className="font-medium">L{r.level} · {r.name}</div><label className="flex items-center gap-1.5 text-xs"><input type="checkbox" checked={a} onChange={(e) => setA(e.target.checked)} />Active</label></div>
      <div className="mt-2 flex items-center gap-2 text-xs text-slate-600">Escalate to <b>{r.escalate_to_role.replace("_", " ").toLowerCase()}</b> when overdue by
        <Input type="number" min={0} className="h-7 w-16 text-xs" value={h} onChange={(e) => setH(Number(e.target.value))} aria-label="Hours after SLA" /> h
        {dirty && <Button size="sm" loading={pending} onClick={() => onSave({ hours_after_sla: h, is_active: a })}>Save</Button>}</div>
    </div>
  );
}

function Settings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["settings"], queryFn: () => api<Setting[]>("/settings") });
  const save = useMutation({
    mutationFn: ({ key, value }: { key: string; value: Record<string, unknown> }) => api(`/settings/${key}`, { method: "PUT", body: { value } }),
    onSuccess: () => { toast.success("Setting saved"); qc.invalidateQueries({ queryKey: ["settings"] }); },
    onError: err,
  });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {q.data?.map((s) => <SettingCard key={s.key} s={s} onSave={(value) => save.mutate({ key: s.key, value })} pending={save.isPending && save.variables?.key === s.key} />)}
    </div>
  );
}

function SettingCard({ s, onSave, pending }: { s: Setting; onSave: (v: Record<string, unknown>) => void; pending: boolean }) {
  const [v, setV] = useState<Record<string, unknown>>(s.value);
  const dirty = JSON.stringify(v) !== JSON.stringify(s.value);
  const simple = Object.entries(v).every(([, x]) => ["boolean", "number", "string"].includes(typeof x));
  return (
    <Card>
      <CardHeader><div><CardTitle className="font-mono text-sm">{s.key}</CardTitle>{s.description && <p className="mt-0.5 text-xs text-slate-500">{s.description}</p>}</div></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {simple ? Object.entries(v).map(([k, x]) => (
          <label key={k} className="flex items-center justify-between gap-3"><span className="text-slate-600">{k.replace(/_/g, " ")}</span>
            {typeof x === "boolean" ? <input type="checkbox" className="size-4 accent-brand-600" checked={x} onChange={(e) => setV({ ...v, [k]: e.target.checked })} />
              : <Input className="h-8 w-40" type={typeof x === "number" ? "number" : "text"} value={String(x)} onChange={(e) => setV({ ...v, [k]: typeof x === "number" ? Number(e.target.value) : e.target.value })} />}
          </label>
        )) : <pre className="max-h-48 overflow-auto rounded-lg bg-slate-50 p-2 text-[11px]">{JSON.stringify(v, null, 2)}</pre>}
        <div className="flex items-center justify-between text-xs text-slate-400"><span>Updated {relTime(s.updated_at)}</span>{dirty && <Button size="sm" loading={pending} onClick={() => onSave(v)}>Save</Button>}</div>
      </CardContent>
    </Card>
  );
}
