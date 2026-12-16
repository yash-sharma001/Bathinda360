import { Link } from "react-router-dom";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Activity, Database, Download, FileSearch, KeyRound, Network, RotateCcw, ScrollText, Server, ShieldCheck, Users } from "lucide-react";
import { Hero, HeroStat, Meter, todayLabel } from "@/components/dashboard";
import { ProvenanceBar } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, ErrorState, Skeleton } from "@/components/ui";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Overview, Page } from "@/lib/types";
import { fmtNumber, relTime } from "@/lib/utils";

type AuditRow = { id: string; created_at: string; actor_name: string | null; actor_role: string | null; action: string; entity_type: string; entity_id: string | null; ip_address: string | null };
type Source = { code: string; name: string; authority: string; adapter_type: string; connection_status: string; connection_label: string; last_sync_at: string | null; last_error: string | null; mapped_records: number };

const ROLES = [
  ["CITIZEN", "Citizens"], ["FIELD_OFFICER", "Field officers"], ["COUNCILLOR", "Ward councillors"], ["DEPARTMENT_HEAD", "Department heads"],
  ["COMMISSIONER", "Commissioner"], ["MAYOR", "Mayor"], ["AUDITOR", "Auditors"], ["SUPER_ADMIN", "Administrators"],
] as const;

function AuditList({ rows, compact = false }: { rows?: AuditRow[]; compact?: boolean }) {
  if (!rows) return <div className="px-5"><Skeleton className="h-64" /></div>;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((a) => (
        <li key={a.id} className="flex items-center gap-3 px-5 py-2 text-sm">
          {!compact && <code className="w-44 shrink-0 truncate rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700">{a.action}</code>}
          <span className="min-w-0 flex-1 truncate text-navy-800">{a.actor_name ?? "System"} <span className="text-xs text-slate-400">{a.actor_role?.replace(/_/g, " ").toLowerCase()}</span></span>
          <span className="whitespace-nowrap text-xs text-slate-400">{relTime(a.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}

function SourceList({ items }: { items?: Source[] }) {
  if (!items) return <div className="px-5"><Skeleton className="h-40" /></div>;
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((s) => (
        <li key={s.code} className="flex items-center gap-3 px-5 py-2.5 text-sm">
          <span className="min-w-0 flex-1"><span className="block truncate font-medium text-navy-900">{s.name}</span><span className="block truncate text-xs text-slate-500">{s.authority}</span></span>
          <Badge tone={s.connection_status === "LIVE_VERIFIED" ? "good" : s.connection_status === "MOCK" ? "demo" : s.connection_status === "ERROR" ? "critical" : "slate"}>{s.connection_label}</Badge>
        </li>
      ))}
    </ul>
  );
}

/** Auditor: assurance desk — data quality, audit trail and integration status; read-only. */
export function AuditorHome() {
  const { can } = useAuth();
  const ov = useQuery({ queryKey: ["overview", "audit", "30d"], queryFn: () => api<Overview>("/analytics/overview", { query: { period: "30d" } }) });
  const audit = useQuery({ queryKey: ["audit", "home"], queryFn: () => api<Page<AuditRow>>("/audit-logs", { query: { page_size: 12 } }), refetchInterval: 30_000 });
  const changes = useQuery({ queryKey: ["audit", "home", "complaint"], queryFn: () => api<Page<AuditRow>>("/audit-logs", { query: { entity_type: "complaint", page_size: 1 } }) });
  const src = useQuery({ queryKey: ["integration-sources"], queryFn: () => api<{ items: Source[]; notice: string }>("/integrations/sources"), enabled: can("integrations:read") });
  const k = ov.data?.kpis;
  const rc = ov.data?.provenance.record_counts;
  const demoShare = rc ? Math.round((rc.demo / Math.max(1, rc.demo + rc.non_demo)) * 100) : null;
  if (ov.error) return <ErrorState error={ov.error} onRetry={() => ov.refetch()} />;

  return (
    <div>
      <Hero variant="auditor">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300"><ShieldCheck className="size-4" />Assurance desk · read-only</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-[28px]">Audit & compliance overview</h1>
            <p className="mt-1 text-sm text-slate-300">{todayLabel()} · last 30 days · personal contact data is withheld from this role</p>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" className="border-white/20 bg-transparent text-white hover:bg-white/10" onClick={() => download("/analytics/report.csv", { period: "30d" }, "bathinda360-audit-30d.csv")}><Download />Export 30-day report</Button>
            <Button asChild className="bg-white text-navy-900 hover:bg-slate-100"><Link to="/app/audit"><ScrollText />Full audit trail</Link></Button>
          </div>
        </div>
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
          {!k ? Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-[104px] bg-white/10" />) : (
            <>
              <HeroStat label="SLA compliance" value={k.sla_compliance_pct == null ? "—" : `${k.sla_compliance_pct}%`} tone={(k.sla_compliance_pct ?? 0) < 70 ? "warn" : "good"} sub="Resolved within SLA ÷ resolved" />
              <HeroStat label="SLA breaches open" value={fmtNumber(k.overdue_now)} tone={k.overdue_now ? "bad" : "good"} sub={`${k.critical_open} critical`} />
              <HeroStat label="Reopened" value={fmtNumber(k.reopened)} tone={k.reopened ? "warn" : undefined} sub="Citizen disputed a resolution" />
              <HeroStat label="Complaint changes logged" value={changes.data ? fmtNumber(changes.data.total) : "…"} sub="Audit entries on complaints (all time)" />
              <HeroStat label="Demo share of records" value={demoShare == null ? "—" : `${demoShare}%`} tone={demoShare ? "warn" : "good"} sub="Records flagged is_demo" />
            </>
          )}
        </div>
      </Hero>
      <ProvenanceBar p={ov.data?.provenance} period={ov.data?.period} />
      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader><div className="flex items-center gap-2"><FileSearch className="size-4 text-slate-500" /><CardTitle>Latest audit events</CardTitle></div><Link to="/app/audit" className="text-sm font-medium text-brand-700 hover:underline">Open trail →</Link></CardHeader>
          <CardContent className="px-0"><AuditList rows={audit.data?.items} /></CardContent>
        </Card>
        <div className="space-y-5 xl:col-span-2">
          <Card>
            <CardHeader><div className="flex items-center gap-2"><Network className="size-4 text-slate-500" /><CardTitle>Integration status</CardTitle></div></CardHeader>
            <CardContent className="px-0"><SourceList items={src.data?.items} />{src.data && <p className="px-5 pt-3 text-xs text-slate-500">{src.data.notice}</p>}</CardContent>
          </Card>
          <Card>
            <CardHeader><div className="flex items-center gap-2"><RotateCcw className="size-4 text-slate-500" /><CardTitle>What to check</CardTitle></div></CardHeader>
            <CardContent>
              <ul className="space-y-2 text-sm text-slate-600">
                <li>• <Link className="text-brand-700 hover:underline" to="/app/complaints?view=overdue">Open SLA breaches</Link> — confirm escalation happened.</li>
                <li>• <Link className="text-brand-700 hover:underline" to="/app/audit">Status changes</Link> — every change records who, when and from where.</li>
                <li>• <Link className="text-brand-700 hover:underline" to="/app/projects">Project expenditure</Link> — planned vs actual (demo records).</li>
              </ul>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

/** Super Admin: system console — users, integrations, sync jobs, sign-ins. */
export function AdminHome() {
  const counts = useQueries({
    queries: ROLES.map(([code]) => ({ queryKey: ["users", "count", code], queryFn: () => api<Page<unknown>>("/users", { query: { role: code, page_size: 1 } }) })),
  });
  const logins = useQuery({ queryKey: ["audit", "logins"], queryFn: () => api<Page<AuditRow>>("/audit-logs", { query: { action: "auth.", page_size: 10 } }), refetchInterval: 30_000 });
  const audit = useQuery({ queryKey: ["audit", "home"], queryFn: () => api<Page<AuditRow>>("/audit-logs", { query: { page_size: 12 } }) });
  const src = useQuery({ queryKey: ["integration-sources"], queryFn: () => api<{ items: Source[]; notice: string }>("/integrations/sources") });
  const jobs = useQuery({ queryKey: ["integration-jobs", "home"], queryFn: () => api<Page<{ id: string; source: string; status: string; started_at: string; records_created: number; records_updated: number; records_failed: number }>>("/integrations/jobs", { query: { page_size: 5 } }) });
  const total = counts.reduce((s, c) => s + (c.data?.total ?? 0), 0);
  const max = Math.max(1, ...counts.map((c) => c.data?.total ?? 0));
  const mock = src.data?.items.filter((s) => s.connection_status === "MOCK").length ?? 0;

  return (
    <div>
      <Hero variant="admin">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-brand-300"><Server className="size-4" />System console</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-[28px]">Platform administration</h1>
            <p className="mt-1 text-sm text-slate-300">{todayLabel()} · demo environment</p>
          </div>
          <div className="flex gap-2">
            <Button asChild className="bg-white text-navy-900 hover:bg-slate-100"><Link to="/app/admin"><KeyRound />Users, SLA & settings</Link></Button>
            <Button asChild variant="outline" className="border-white/20 bg-transparent text-white hover:bg-white/10"><Link to="/app/integrations"><Network />Integration Hub</Link></Button>
          </div>
        </div>
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <HeroStat label="User accounts" value={counts.every((c) => c.data) ? fmtNumber(total) : "…"} sub="All roles, incl. demo" />
          <HeroStat label="Integration sources" value={src.data ? src.data.items.length : "…"} sub={`${mock} mock · 0 live`} tone={mock ? "warn" : undefined} />
          <HeroStat label="Sync jobs run" value={jobs.data ? fmtNumber(jobs.data.total) : "…"} sub="Integration Hub history" />
          <HeroStat label="Audit events" value={audit.data ? fmtNumber(audit.data.total) : "…"} sub="Append-only trail" />
        </div>
      </Hero>
      <div className="grid gap-5 xl:grid-cols-3">
        <Card>
          <CardHeader><div className="flex items-center gap-2"><Users className="size-4 text-slate-500" /><CardTitle>Accounts by role</CardTitle></div></CardHeader>
          <CardContent>
            <ul className="space-y-2.5">
              {ROLES.map(([code, label], i) => (
                <li key={code} className="grid grid-cols-[130px_1fr_40px] items-center gap-3 text-sm">
                  <span className="truncate text-navy-800">{label}</span>
                  <Meter value={counts[i].data?.total ?? 0} max={max} tone="brand" />
                  <span className="tnum text-right font-medium">{counts[i].data?.total ?? "…"}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><div className="flex items-center gap-2"><Activity className="size-4 text-slate-500" /><CardTitle>Recent sign-ins</CardTitle></div></CardHeader>
          <CardContent className="px-0"><AuditList compact rows={logins.data?.items} /></CardContent>
        </Card>
        <Card>
          <CardHeader><div className="flex items-center gap-2"><Database className="size-4 text-slate-500" /><CardTitle>Integrations</CardTitle></div><Link to="/app/integrations" className="text-sm font-medium text-brand-700 hover:underline">Hub →</Link></CardHeader>
          <CardContent className="px-0"><SourceList items={src.data?.items} /></CardContent>
        </Card>
      </div>
      <Card className="mt-5">
        <CardHeader><div className="flex items-center gap-2"><ScrollText className="size-4 text-slate-500" /><CardTitle>Latest audit events</CardTitle></div><Link to="/app/audit" className="text-sm font-medium text-brand-700 hover:underline">Audit trail →</Link></CardHeader>
        <CardContent className="px-0"><AuditList rows={audit.data?.items} /></CardContent>
      </Card>
    </div>
  );
}
