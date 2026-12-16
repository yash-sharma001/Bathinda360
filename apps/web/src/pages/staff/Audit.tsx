import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { Badge, Button, Card, Input, PageHeader, Select, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/utils";

type Entry = { id: string; created_at: string; actor_name: string | null; actor_role: string | null; action: string; entity_type: string | null; entity_id: string | null; before: unknown; after: unknown; ip_address?: string | null; request_id?: string | null };

const PREFIXES = ["", "auth.", "complaint.", "user.", "settings.", "sla.", "integration.", "project.", "infrastructure.", "sanitation.", "ai."];

export default function Audit() {
  const [action, setAction] = useState("");
  const [entity, setEntity] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["audit", action, entity, page],
    queryFn: () => api<{ items: Entry[]; total: number; page: number; page_size: number }>("/audit-logs", { query: { action: action || undefined, entity_id: entity || undefined, page, page_size: 50 } }),
    placeholderData: keepPreviousData,
  });
  return (
    <div>
      <PageHeader title="Audit trail" subtitle="Append-only record of sign-ins, decisions, data changes and AI assistant queries." />
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <Select className="w-48" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} aria-label="Action type">
            {PREFIXES.map((p) => <option key={p} value={p}>{p ? p.replace(".", "") : "All actions"}</option>)}
          </Select>
          <Input className="w-80" placeholder="Filter by entity ID (e.g. complaint UUID)" defaultValue={entity} aria-label="Entity ID"
            onKeyDown={(e) => { if (e.key === "Enter") { setEntity((e.target as HTMLInputElement).value.trim()); setPage(1); } }} />
          <span className="ml-auto inline-flex items-center gap-1.5 text-xs text-slate-500"><ShieldCheck className="size-4" />{q.data ? `${q.data.total} entries` : ""}</span>
        </div>
        <Table>
          <thead><tr><Th>Time</Th><Th>Actor</Th><Th>Action</Th><Th>Entity</Th><Th /></tr></thead>
          <tbody>{q.data?.items.map((a) => (
            <Fragment key={a.id}>
              <tr className="hover:bg-slate-50">
                <Td className="whitespace-nowrap text-xs">{fmtDateTime(a.created_at)}</Td>
                <Td className="text-xs">{a.actor_name ?? <span className="text-slate-400">System</span>}{a.actor_role && <div className="text-slate-400">{a.actor_role.replace("_", " ").toLowerCase()}</div>}</Td>
                <Td><Badge tone="slate" className="font-mono text-[11px] font-normal">{a.action}</Badge></Td>
                <Td className="text-xs">{a.entity_type ?? "—"}{a.entity_id && (a.entity_type === "complaint"
                  ? <Link to={`/app/complaints/${a.entity_id}`} className="ml-1 font-mono text-brand-700 hover:underline">{a.entity_id.slice(0, 8)}…</Link>
                  : <span className="ml-1 font-mono text-slate-500">{a.entity_id.slice(0, 12)}</span>)}</Td>
                <Td>{(a.before != null || a.after != null) && <Button size="sm" variant="ghost" onClick={() => setOpen(open === a.id ? null : a.id)}>{open === a.id ? "Hide" : "Details"}</Button>}</Td>
              </tr>
              {open === a.id && <tr><Td colSpan={5} className="bg-slate-50">
                <div className="grid gap-3 text-[11px] md:grid-cols-2">
                  <div><div className="mb-1 font-semibold text-slate-500">Before</div><pre className="max-h-60 overflow-auto rounded bg-white p-2">{JSON.stringify(a.before, null, 2) ?? "—"}</pre></div>
                  <div><div className="mb-1 font-semibold text-slate-500">After</div><pre className="max-h-60 overflow-auto rounded bg-white p-2">{JSON.stringify(a.after, null, 2) ?? "—"}</pre></div>
                </div>
                {a.request_id && <div className="mt-2 text-[11px] text-slate-400">Request {a.request_id}</div>}
              </Td></tr>}
            </Fragment>
          ))}</tbody>
        </Table>
        {q.data && q.data.total > q.data.page_size && (
          <div className="flex justify-end gap-2 border-t border-slate-100 p-3">
            <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button size="sm" variant="outline" disabled={page * q.data.page_size >= q.data.total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        )}
      </Card>
    </div>
  );
}
