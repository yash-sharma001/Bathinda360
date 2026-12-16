import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bell, BellOff, CheckCheck, ClipboardList, Info, Megaphone, MessageCircle, Settings2, Siren } from "lucide-react";
import { Badge, Button, Callout, Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { CATEGORY_ICON } from "@/components/updates";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Notification, NotificationPage, UpdatePreferences } from "@/lib/types";
import { cn, fmtDateTime, relTime } from "@/lib/utils";

type Kind = "all" | "updates" | "activity";

function Item({ n, onOpen }: { n: Notification; onOpen: (n: Notification) => void }) {
  const isUpdate = n.entity_type === "announcement";
  const urgent = n.title.startsWith("URGENT");
  const Icon = isUpdate ? (urgent ? Siren : Megaphone) : ClipboardList;
  return (
    <button onClick={() => onOpen(n)} className={cn("flex w-full gap-3 border-b border-slate-100 px-4 py-3.5 text-left transition last:border-0 hover:bg-slate-50", n.status === "UNREAD" && "bg-brand-50/40")}>
      <span className={cn("mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg", urgent ? "bg-red-50 text-red-700" : isUpdate ? "bg-brand-50 text-brand-700" : "bg-accent-50 text-accent-700")}>
        <Icon className="size-4" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className={cn("text-sm text-navy-900", n.status === "UNREAD" ? "font-semibold" : "font-medium")}>{n.title}</span>
          <Badge tone={isUpdate ? "accent" : "info"} className="text-[10px]">{isUpdate ? "City update" : "My activity"}</Badge>
        </span>
        <span className="mt-0.5 line-clamp-2 block text-sm text-slate-600">{n.body}</span>
        <span className="mt-1 block text-xs text-slate-400" title={fmtDateTime(n.created_at)}>{relTime(n.created_at)}</span>
      </span>
      {n.status === "UNREAD" && <span className="mt-2 size-2.5 shrink-0 rounded-full bg-brand-600" aria-label="Unread" />}
    </button>
  );
}

function Preferences() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notification-prefs"], queryFn: () => api<UpdatePreferences>("/notifications/preferences") });
  const [enabled, setEnabled] = useState(true);
  const [topics, setTopics] = useState<string[]>([]);
  useEffect(() => { if (q.data) { setEnabled(q.data.city_updates.enabled); setTopics(q.data.city_updates.topics); } }, [q.data]);
  const save = useMutation({
    mutationFn: () => api<UpdatePreferences>("/notifications/preferences", { method: "PUT", body: { enabled, topics } }),
    onSuccess: (d) => { qc.setQueryData(["notification-prefs"], d); toast.success("Preferences saved"); },
  });
  if (!q.data) return <Skeleton className="h-64" />;
  const dirty = enabled !== q.data.city_updates.enabled || topics.slice().sort().join() !== q.data.city_updates.topics.slice().sort().join();
  return (
    <Card className="p-5">
      <div className="flex items-center gap-2 font-semibold text-navy-900"><Settings2 className="size-4 text-brand-600" />City update preferences</div>
      <p className="mt-1 text-sm text-slate-600">
        You get updates for {q.data.ward ? <b>Ward {String(q.data.ward.number).padStart(2, "0")} ({q.data.ward.name})</b> : "your ward"} and for the whole city.
      </p>
      <label className="mt-4 flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2.5">
        <span className="text-sm font-medium text-navy-900">Receive city updates</span>
        <input type="checkbox" className="size-4 accent-brand-600" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
      </label>
      <fieldset className={cn("mt-3 space-y-1", !enabled && "opacity-50")} disabled={!enabled}>
        <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Topics</legend>
        {q.data.categories.map((c) => {
          const Icon = CATEGORY_ICON[c.code];
          return (
            <label key={c.code} className="flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-slate-50">
              <input type="checkbox" className="size-4 accent-brand-600" checked={topics.includes(c.code)}
                onChange={(e) => setTopics((t) => (e.target.checked ? [...t, c.code] : t.filter((x) => x !== c.code)))} />
              {Icon && <Icon className="size-4 text-slate-400" />}{c.label}
            </label>
          );
        })}
      </fieldset>
      <Button className="mt-4 w-full" disabled={!dirty} loading={save.isPending} onClick={() => save.mutate()}>Save preferences</Button>
      <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-4 text-xs text-slate-500">
        <p className="flex items-center gap-1.5"><Bell className="size-3.5" />In-app: on</p>
        <p className="flex items-center gap-1.5"><BellOff className="size-3.5" />SMS and email: not connected yet (no approved provider)</p>
      </div>
    </Card>
  );
}

type WaMe = { opt_in: boolean; phone: string | null; has_phone: boolean; mode: string; label: string };

/** WhatsApp on/off for the signed-in person (citizens and staff). */
function WhatsAppCard() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["me-whatsapp"], queryFn: () => api<WaMe>("/me/whatsapp") });
  const m = useMutation({
    mutationFn: (opt_in: boolean) => api<WaMe>("/me/whatsapp", { method: "PUT", body: { opt_in } }),
    onSuccess: (d) => { qc.setQueryData(["me-whatsapp"], d); toast.success(d.opt_in ? "WhatsApp messages on" : "WhatsApp messages off"); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not save"),
  });
  if (!q.data || q.data.mode === "off") return null;
  const d = q.data;
  return (
    <Card className="p-5" data-testid="whatsapp-card">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-navy-900"><MessageCircle className="size-4 text-emerald-600" />WhatsApp</h2>
      <p className="mt-1 text-xs text-slate-500">Get complaint updates, new jobs, confirmation requests and reports on WhatsApp, and reply there.</p>
      <label className={cn("mt-3 flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2.5", d.has_phone ? "cursor-pointer" : "opacity-60")}>
        <span className="text-sm font-medium text-navy-900">WhatsApp messages{d.phone ? <span className="block text-xs font-normal text-slate-500">to {d.phone}</span> : null}</span>
        <input type="checkbox" className="size-4 accent-emerald-600" checked={d.opt_in} disabled={!d.has_phone || m.isPending} onChange={(e) => m.mutate(e.target.checked)} aria-label="WhatsApp messages" />
      </label>
      {!d.has_phone && <p className="mt-2 text-xs text-slate-500">Add a mobile number to your account to use WhatsApp.</p>}
      {d.mode === "demo" && <p className="mt-2 rounded-md bg-amber-50 px-2 py-1.5 text-[11px] text-amber-900">Demo: WhatsApp is not connected yet. Messages appear in the in-app WhatsApp simulator only.</p>}
    </Card>
  );
}

/** Full Notification Center, used by citizens (/citizen/notifications) and staff (/app/notifications). */
export default function NotificationCenter() {
  const { user } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const kind = (sp.get("kind") as Kind) || "all";
  const unreadOnly = sp.get("unread") === "1";
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [kind, unreadOnly]);
  const q = useQuery({
    queryKey: ["notifications", "center", kind, unreadOnly, page],
    queryFn: () => api<NotificationPage>("/notifications", { query: { channel: "IN_APP", kind: kind === "all" ? undefined : kind, unread_only: unreadOnly || undefined, page, page_size: 20 } }),
    refetchInterval: 30_000,
  });
  const invalidate = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const readAll = useMutation({ mutationFn: () => api("/notifications/read-all", { method: "POST" }), onSuccess: invalidate });
  const read = useMutation({ mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }), onSuccess: invalidate });
  const open = (n: Notification) => { if (n.status === "UNREAD") read.mutate(n.id); if (n.link) nav(n.link); };
  const isCitizen = user?.role.code === "CITIZEN";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }); };
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1;

  return (
    <div className={cn(isCitizen && "mx-auto max-w-6xl px-4 py-10 md:px-6")}>
      <PageHeader eyebrow="Notification Center" title="Notifications"
        subtitle="Updates on your complaints and work, plus official city and ward updates."
        actions={<Button variant="outline" disabled={!q.data?.unread} loading={readAll.isPending} onClick={() => readAll.mutate()}><CheckCheck />Mark all read</Button>} />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl bg-slate-100 p-1" role="tablist">
              {([["all", "All", q.data?.unread], ["updates", "City updates", q.data?.unread_updates], ["activity", isCitizen ? "My complaints" : "My work", q.data ? q.data.unread - q.data.unread_updates : undefined]] as const).map(([k, label, count]) => (
                <button key={k} role="tab" aria-selected={kind === k} onClick={() => set("kind", k === "all" ? "" : k)}
                  className={cn("inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition", kind === k ? "bg-white text-navy-900 shadow-sm" : "text-slate-500 hover:text-navy-800")}>
                  {label}{!!count && <span className="rounded-full bg-brand-600 px-1.5 text-[10px] font-bold leading-4 text-white">{count}</span>}
                </button>
              ))}
            </div>
            <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-sm text-slate-600">
              <input type="checkbox" className="size-4 accent-brand-600" checked={unreadOnly} onChange={(e) => set("unread", e.target.checked ? "1" : "")} />Unread only
            </label>
          </div>
          <Card className="overflow-hidden p-0">
            {q.error ? <div className="p-4"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div> : !q.data ? (
              <div className="space-y-2 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16" />)}</div>
            ) : q.data.items.length === 0 ? (
              <EmptyState icon={Bell} title="Nothing here" body={unreadOnly ? "You have read everything." : "Notifications will appear here."} />
            ) : (
              <div data-testid="notification-list">{q.data.items.map((n) => <Item key={n.id} n={n} onOpen={open} />)}</div>
            )}
          </Card>
          {pages > 1 && (
            <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
              <span>Page {page} of {pages}</span>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          )}
          <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-500"><Info className="size-3.5" />Browse every published update in the <Link to="/info" className="font-medium text-brand-700 hover:underline">Bathinda Info Center</Link>.</p>
        </div>
        <aside className="space-y-6">{isCitizen && <Preferences />}<WhatsAppCard /></aside>
      </div>
      {!isCitizen && (
        <Callout tone="slate" className="mt-6" icon={Megaphone} title="City updates for staff">
          Staff see city updates for their own ward where relevant (councillors). Officials who can publish updates do so from <b>City updates</b> in the menu.
        </Callout>
      )}
    </div>
  );
}
