import { Fragment, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Download, ExternalLink, FileUp, PlugZap, RefreshCw, ShieldAlert } from "lucide-react";
import { Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, ErrorState, PageHeader, Skeleton, Table, Td, Th } from "@/components/ui";
import { api, ApiError, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, relTime } from "@/lib/utils";

type Source = {
  id: string; code: string; name: string; authority: string; adapter_type: string; public_url: string | null; connection_status: string; connection_label: string;
  is_enabled: boolean; capabilities: string[]; verified_capabilities_note: string | null; secret_env_var: string | null; last_sync_at: string | null;
  last_error: string | null; mapped_records: number; can_sync: boolean; can_upload: boolean;
};
type Job = { id: string; source: { code: string; name: string }; trigger: string; status: string; started_at: string; finished_at: string | null; records_seen: number; records_created: number; records_updated: number; records_skipped: number; records_failed: number; errors: { row?: number; external_id?: string; error: string }[]; is_simulated: boolean };

const CONN_TONE: Record<string, "slate" | "demo" | "info" | "good" | "critical"> = { NOT_CONNECTED: "slate", MOCK: "demo", CONFIGURED: "info", LIVE_VERIFIED: "good", ERROR: "critical" };
const JOB_TONE: Record<string, "good" | "warning" | "critical" | "slate"> = { SUCCEEDED: "good", PARTIAL: "warning", FAILED: "critical", RUNNING: "slate" };

export default function Integrations() {
  const { can } = useAuth();
  const manage = can("integrations:manage");
  const qc = useQueryClient();
  const sources = useQuery({ queryKey: ["int-sources"], queryFn: () => api<{ items: Source[]; notice: string }>("/integrations/sources") });
  const jobs = useQuery({ queryKey: ["int-jobs"], queryFn: () => api<{ items: Job[]; total: number }>("/integrations/jobs", { query: { page_size: 20 } }) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["int-sources"] }); qc.invalidateQueries({ queryKey: ["int-jobs"] }); qc.invalidateQueries({ queryKey: ["complaints"] }); };
  const test = useMutation({
    mutationFn: (code: string) => api<{ ok: boolean; status: string; message: string }>(`/integrations/sources/${code}/test`, { method: "POST" }),
    onSuccess: (r) => { (r.ok ? toast.info : toast.warning)(r.message); refresh(); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Test failed"),
  });
  const sync = useMutation({
    mutationFn: (code: string) => api<Job>(`/integrations/sources/${code}/sync`, { method: "POST" }),
    onSuccess: (j) => { toast.success(`Simulated sync: ${j.records_created} created, ${j.records_skipped} skipped as duplicates`); refresh(); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Sync failed"),
  });
  if (sources.error) return <ErrorState error={sources.error} onRetry={() => sources.refetch()} />;

  return (
    <div>
      <PageHeader title="Integration Hub" subtitle="Connections to existing municipal and state portals, imports and sync history." />
      <Callout tone="warning" icon={ShieldAlert} title="No live government integration is active" className="mb-5">
        Bathinda 360 does not have authorised API access to MC Bathinda e-Services, mSeva, Digital MC House or BDA systems. Portal adapters below are <b>mock adapters</b> that produce clearly-labelled simulated records so the import and deduplication pipeline can be demonstrated. CSV import and signed webhooks are functional.
      </Callout>
      <div className="grid gap-4 lg:grid-cols-2">
        {!sources.data ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-48" />) : sources.data.items.map((s) => (
          <Card key={s.id}>
            <CardHeader>
              <div><CardTitle>{s.name}</CardTitle><div className="mt-0.5 text-xs text-slate-500">{s.authority}</div></div>
              <Badge tone={CONN_TONE[s.connection_status] ?? "slate"}>{s.connection_label}</Badge>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {s.verified_capabilities_note && <p className="text-slate-600">{s.verified_capabilities_note}</p>}
              <div className="flex flex-wrap gap-1.5">{s.capabilities.map((c) => <Badge key={c} tone="slate" className="font-normal">{c}</Badge>)}</div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                <span>Adapter: {s.adapter_type}</span><span>Mapped records: {s.mapped_records}</span>
                <span>Last sync: {s.last_sync_at ? relTime(s.last_sync_at) : "never"}</span>
                {s.secret_env_var && <span>Secret: env <code>{s.secret_env_var}</code></span>}
              </div>
              {s.last_error && <p className="text-xs text-amber-800">{s.last_error}</p>}
              <div className="flex flex-wrap gap-2 pt-1">
                {s.public_url && <Button asChild size="sm" variant="ghost"><a href={s.public_url} target="_blank" rel="noopener noreferrer"><ExternalLink />Open portal</a></Button>}
                {manage && <Button size="sm" variant="outline" loading={test.isPending && test.variables === s.code} onClick={() => test.mutate(s.code)}><PlugZap />Check status</Button>}
                {manage && s.can_sync && <Button size="sm" variant="outline" loading={sync.isPending && sync.variables === s.code} onClick={() => sync.mutate(s.code)}><RefreshCw />Run simulated sync</Button>}
                {s.can_upload && <CsvUpload enabled={manage} onDone={refresh} />}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
      <Card className="mt-5 overflow-hidden">
        <CardHeader><CardTitle>Sync history</CardTitle><span className="text-xs text-slate-500">{jobs.data ? `${jobs.data.total} jobs` : ""}</span></CardHeader>
        {jobs.data?.items.length === 0 ? <CardContent><p className="text-sm text-slate-500">No sync jobs yet.</p></CardContent> : (
          <Table>
            <thead><tr><Th>Started</Th><Th>Source</Th><Th>Trigger</Th><Th>Status</Th><Th className="text-right">Seen</Th><Th className="text-right">Created</Th><Th className="text-right">Updated</Th><Th className="text-right">Duplicates skipped</Th><Th className="text-right">Failed</Th></tr></thead>
            <tbody>{jobs.data?.items.map((j) => (<Fragment key={j.id}>
              <tr>
                <Td className="whitespace-nowrap text-xs">{fmtDateTime(j.started_at)}</Td>
                <Td className="text-xs">{j.source.name}{j.is_simulated && <Badge tone="demo" className="ml-1.5 text-[10px]">SIMULATED</Badge>}</Td>
                <Td className="text-xs">{j.trigger.toLowerCase()}</Td>
                <Td><Badge tone={JOB_TONE[j.status]}>{j.status.toLowerCase()}</Badge></Td>
                {[j.records_seen, j.records_created, j.records_updated, j.records_skipped, j.records_failed].map((n, i) => <Td key={i} className="tnum text-right">{n}</Td>)}
              </tr>
              {j.errors.length > 0 && <tr><Td colSpan={9} className="bg-slate-50 text-xs text-slate-600">
                <details><summary className="cursor-pointer">{j.errors.length} issue(s)</summary>
                  <ul className="mt-1 space-y-0.5">{j.errors.slice(0, 20).map((e, i) => <li key={i}>{e.row ? `Row ${e.row}` : e.external_id}: {e.error}</li>)}</ul></details>
              </Td></tr>}
            </Fragment>))}</tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}

function CsvUpload({ enabled, onDone }: { enabled: boolean; onDone: () => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const m = useMutation({
    mutationFn: (file: File) => { const fd = new FormData(); fd.append("file", file); return api<Job>("/integrations/csv-import", { method: "POST", body: fd }); },
    onSuccess: (j) => { toast.success(`Import ${j.status.toLowerCase()}: ${j.records_created} created, ${j.records_updated} updated, ${j.records_skipped} duplicates skipped, ${j.records_failed} failed`); onDone(); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Import failed"),
  });
  return (
    <>
      <Button size="sm" variant="ghost" onClick={() => download("/integrations/csv-template", {}, "bathinda360-complaints-template.csv")}><Download />Template</Button>
      {enabled && <>
        <input ref={ref} type="file" accept=".csv,text/csv" className="sr-only" data-testid="csv-input" onChange={(e) => { const f = e.target.files?.[0]; if (f) m.mutate(f); e.target.value = ""; }} />
        <Button size="sm" loading={m.isPending} onClick={() => ref.current?.click()}><FileUp />Upload CSV</Button>
      </>}
    </>
  );
}
