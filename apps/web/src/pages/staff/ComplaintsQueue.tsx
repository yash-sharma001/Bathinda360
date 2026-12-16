import { useMemo } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ClipboardList, Search, Sparkles } from "lucide-react";
import { DemoTag, PriorityBadge, SlaIndicator, StatusBadge } from "@/components/domain";
import { Badge, Button, Card, EmptyState, ErrorState, Input, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ComplaintListItem, Department, Page, Ward } from "@/lib/types";
import { cn, relTime } from "@/lib/utils";

type View = { key: string; label: string; query: Record<string, unknown> };

export default function ComplaintsQueue() {
  const { t } = useTranslation();
  const { user, can } = useAuth();
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const isField = user?.role.code === "FIELD_OFFICER";
  const isCouncillor = user?.role.code === "COUNCILLOR";
  const views: View[] = useMemo(() => isField
    ? [
        { key: "active", label: "My active work", query: { status: ["ASSIGNED", "IN_PROGRESS"] } },
        { key: "awaiting", label: "Awaiting confirmation", query: { status: ["PENDING_APPROVAL"] } },
        { key: "overdue", label: "Overdue", query: { overdue: true } },
        { key: "all", label: "All assigned", query: {} },
      ]
    : [
        ...(isCouncillor ? [] : [{ key: "review", label: "Needs review", query: { untriaged: true } as Record<string, unknown> }]),
        { key: "open", label: "Open", query: { status: ["OPEN"] } },
        { key: "overdue", label: "Overdue", query: { overdue: true } },
        { key: "approval", label: "Awaiting confirmation", query: { status: ["PENDING_APPROVAL"] } },
        { key: "resolved", label: "Resolved / closed", query: { status: ["RESOLVED", "CLOSED"] } },
        { key: "all", label: "All", query: {} },
      ], [isField, isCouncillor]);
  const viewKey = sp.get("view") ?? (can("complaint:triage") ? "review" : views[0].key);
  const view = views.find((v) => v.key === viewKey) ?? views[0];
  const page = Number(sp.get("page") ?? 1);
  const filters = { q: sp.get("q") ?? "", ward_id: sp.get("ward") ?? "", department_id: sp.get("dept") ?? "", priority: sp.get("priority") ?? "", sort: sp.get("sort") ?? (view.key === "overdue" ? "sla_due_at" : "-created_at") };
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); if (k !== "page") n.delete("page"); setSp(n, { replace: true }); };

  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards") });
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => api<Department[]>("/departments") });
  const q = useQuery({
    queryKey: ["complaints", view.key, filters, page],
    queryFn: () => api<Page<ComplaintListItem>>("/complaints", { query: { ...view.query, q: filters.q, ward_id: filters.ward_id, department_id: filters.department_id, priority: filters.priority ? [filters.priority] : undefined, sort: filters.sort, page, page_size: 25 } }),
    placeholderData: keepPreviousData,
  });
  const data = q.data;
  const seesAll = can("complaint:read_all");

  return (
    <div>
      <PageHeader
        eyebrow={isCouncillor && user?.ward ? `Ward ${user.ward.number} · ${user.ward.name}` : user?.department ? user.department.name : seesAll ? "All departments" : undefined}
        title={isField ? "My work queue" : t("nav.complaints")}
        subtitle={isField ? "Complaints assigned to you. Update progress and upload evidence from the field." : isCouncillor ? "Every complaint filed in your ward. Open one to follow its progress or add a remark for the department." : "Review AI suggestions, assign field officers and approve resolutions."}
      />
      <div className="mb-4 flex flex-wrap gap-1.5" role="tablist">
        {views.map((v) => (
          <button key={v.key} role="tab" aria-selected={v.key === view.key} onClick={() => set("view", v.key)}
            className={cn("rounded-full px-3.5 py-1.5 text-[13px] font-medium transition", v.key === view.key ? "bg-navy-900 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:ring-slate-300")}>
            {v.label}
          </button>
        ))}
      </div>
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <div className="relative min-w-56 flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
            <Input placeholder="Search reference or title…" defaultValue={filters.q} className="pl-9" onKeyDown={(e) => { if (e.key === "Enter") set("q", (e.target as HTMLInputElement).value); }} onBlur={(e) => set("q", e.target.value)} aria-label="Search complaints" />
          </div>
          {!isCouncillor && (
            <Select className="w-44" value={filters.ward_id} onChange={(e) => set("ward", e.target.value)} aria-label="Ward">
              <option value="">All wards</option>
              {wards.data?.map((w) => <option key={w.id} value={w.id}>{w.number}. {w.name}</option>)}
            </Select>
          )}
          {seesAll && (
            <Select className="w-52" value={filters.department_id} onChange={(e) => set("dept", e.target.value)} aria-label="Department">
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
          )}
          <Select className="w-36" value={filters.priority} onChange={(e) => set("priority", e.target.value)} aria-label="Priority">
            <option value="">Any priority</option>
            {["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((p) => <option key={p} value={p}>{t(`priority.${p}`)}</option>)}
          </Select>
          <Select className="w-44" value={filters.sort} onChange={(e) => set("sort", e.target.value)} aria-label="Sort">
            <option value="-created_at">Newest first</option>
            <option value="created_at">Oldest first</option>
            <option value="sla_due_at">SLA due soonest</option>
            <option value="-priority">Highest priority</option>
            <option value="-updated_at">Recently updated</option>
          </Select>
        </div>
        {q.error && <div className="p-4"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div>}
        {q.isLoading && <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div>}
        {data && data.items.length === 0 && <div className="p-6"><EmptyState icon={ClipboardList} title="Nothing here" body="No complaints match this view and filters." /></div>}
        {data && data.items.length > 0 && (
          <Table>
            <thead>
              <tr><Th>Reference</Th><Th>Complaint</Th><Th>Ward</Th><Th>Status</Th><Th>Priority</Th><Th>Assigned to</Th><Th>SLA</Th></tr>
            </thead>
            <tbody className={cn(q.isFetching && "opacity-60")}>
              {data.items.map((c) => (
                <tr key={c.id} className="cursor-pointer hover:bg-slate-50/80" onClick={() => nav(`/app/complaints/${c.id}`)}>
                  <Td className="whitespace-nowrap"><Link to={`/app/complaints/${c.id}`} className="font-mono text-xs font-medium text-brand-700 hover:underline" onClick={(e) => e.stopPropagation()}>{c.reference_no}</Link><div className="text-[11px] text-slate-400">{relTime(c.created_at)}</div></Td>
                  <Td className="max-w-md">
                    <div className="flex items-center gap-1.5"><span className="truncate font-medium">{c.title}</span>{c.is_demo && <DemoTag />}</div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
                      {c.category ? c.category.name : <span className="inline-flex items-center gap-1 text-brand-700"><Sparkles className="size-3" />AI: {c.ai_category_code?.replace(/_/g, " ").toLowerCase()} — review</span>}
                      {c.authority !== "MC" && <Badge tone="warning" className="text-[10px]">{c.authority}</Badge>}
                    </div>
                  </Td>
                  <Td className="whitespace-nowrap text-xs">{c.ward ? `${c.ward.number}. ${c.ward.name}` : "—"}</Td>
                  <Td><StatusBadge status={c.status} /></Td>
                  <Td><PriorityBadge priority={c.priority} /></Td>
                  <Td className="text-xs">{c.current_assignee?.full_name ?? <span className="text-slate-400">Unassigned</span>}</Td>
                  <Td className="whitespace-nowrap"><SlaIndicator due={c.sla_due_at} overdue={c.is_overdue} done={["RESOLVED", "CLOSED", "REJECTED"].includes(c.status)} />{c.escalation_level > 0 && <Badge tone="critical" className="ml-1 text-[10px]">L{c.escalation_level}</Badge>}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data && data.total > data.page_size && (
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
            <span>{t("common.showing", { from: (page - 1) * data.page_size + 1, to: Math.min(page * data.page_size, data.total), total: data.total })}</span>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>{t("common.previous")}</Button>
              <Button size="sm" variant="outline" disabled={page * data.page_size >= data.total} onClick={() => set("page", String(page + 1))}>{t("common.next")}</Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
