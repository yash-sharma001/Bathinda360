import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, BookOpen, CheckCircle2, Eye, FileUp, FlaskConical, Gauge, RefreshCw, Search, Sparkles, Upload } from "lucide-react";
import { useAiStatus } from "@/components/ai";
import {
  Badge, Button, Callout, Card, CardContent, Dialog, DialogContent, EmptyState, ErrorState, Field, Input, PageHeader, Select, Skeleton,
  Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Textarea, Th,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { cn, fmtDateTime } from "@/lib/utils";

type Doc = {
  id: string; title: string; source_type: "UPLOAD" | "TEXT" | "SYSTEM"; system_key: string | null; source_url: string | null; publisher: string;
  language: string; audience: "PUBLIC" | "STAFF"; status: "DRAFT" | "APPROVED" | "ARCHIVED"; file_name: string | null; ingest_status: string;
  ingest_error: string | null; chunk_count: number; embedding_model: string | null; is_demo: boolean; characters: number;
  approved_at: string | null; created_at: string; updated_at: string;
};
type DocDetail = Doc & { chunks: { ordinal: number; heading: string | null; text: string; has_embedding: boolean }[] };
type Hit = { chunk_id: string; title: string; heading: string | null; text: string; audience: string; score: number; matched_by: string[]; is_demo: boolean };
type Eval = { questions: number; hit_at_1: number; hit_at_3: number; mrr: number; mode: string;
  rows: { question: string; expected: string[]; retrieved: string[]; rank: number | null }[] };
type Interaction = {
  id: string; channel: string; question: string; answer: string; mode: string; model: string | null; citations: { id: string; title: string }[];
  tool_calls: { tool: string; ok: boolean }[]; grounding: Record<string, unknown>; latency_ms: number; input_tokens: number | null;
  output_tokens: number | null; helpful: boolean | null; created_at: string;
};

const STATUS_TONE = { DRAFT: "warning", APPROVED: "good", ARCHIVED: "slate" } as const;

export default function Knowledge() {
  const status = useAiStatus();
  const s = status.data;
  return (
    <div>
      <PageHeader eyebrow="Intelligence" title="Knowledge base & AI"
        subtitle="Documents the AI assistants may answer from. Uploads stay in draft until approved; every answer cites the passages it used." />
      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <StatusTile icon={Sparkles} label="Answer generation" value={s ? (s.generation.enabled ? "Claude connected" : "Not connected") : "…"}
          sub={s?.generation.enabled ? s.generation.model ?? "" : "Answers quote the best passages. Set LLM_PROVIDER=anthropic and LLM_API_KEY to enable AI answers."}
          tone={s?.generation.enabled ? "good" : "warning"} />
        <StatusTile icon={Search} label="Retrieval" value={s ? (s.retrieval.mode === "hybrid" ? "Semantic + full-text" : "Full-text") : "…"}
          sub={s?.retrieval.mode === "hybrid" ? `Embeddings: ${s.retrieval.embedding_model}` : "Set EMBEDDING_PROVIDER (e.g. voyage) to add semantic search."} tone="slate" />
        <StatusTile icon={BookOpen} label="Approved knowledge" value={s ? `${s.knowledge.approved_documents} documents` : "…"}
          sub={s ? `${s.knowledge.passages} searchable passages` : ""} tone="slate" />
      </div>
      <Tabs defaultValue="docs">
        <TabsList>
          <TabsTrigger value="docs" className="gap-1.5"><BookOpen className="size-4" />Documents</TabsTrigger>
          <TabsTrigger value="search" className="gap-1.5"><Search className="size-4" />Test search</TabsTrigger>
          <TabsTrigger value="quality" className="gap-1.5"><Gauge className="size-4" />Retrieval quality</TabsTrigger>
          <TabsTrigger value="log" className="gap-1.5"><FlaskConical className="size-4" />AI answer log</TabsTrigger>
        </TabsList>
        <TabsContent value="docs" className="mt-4"><Documents /></TabsContent>
        <TabsContent value="search" className="mt-4"><TestSearch /></TabsContent>
        <TabsContent value="quality" className="mt-4"><Quality /></TabsContent>
        <TabsContent value="log" className="mt-4"><Log /></TabsContent>
      </Tabs>
    </div>
  );
}

function StatusTile({ icon: Icon, label, value, sub, tone }: { icon: React.ElementType; label: string; value: string; sub: string; tone: "good" | "warning" | "slate" }) {
  return (
    <Card><CardContent className="pt-5">
      <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-slate-500"><Icon className="size-4" />{label}</div>
      <p className={cn("mt-1 text-lg font-semibold", tone === "good" ? "text-good-text" : tone === "warning" ? "text-amber-800" : "text-navy-900")}>{value}</p>
      <p className="mt-0.5 text-xs text-slate-500">{sub}</p>
    </CardContent></Card>
  );
}

function Documents() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [upload, setUpload] = useState(false);
  const list = useQuery({ queryKey: ["knowledge", filter], queryFn: () => api<{ items: Doc[]; counts: Record<string, number> }>("/knowledge/documents", { query: { status: filter || undefined } }) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["knowledge"] }); qc.invalidateQueries({ queryKey: ["ai-status"] }); };
  const setStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: Doc["status"] }) => api<Doc>(`/knowledge/documents/${id}`, { method: "PATCH", body: { status } }),
    onSuccess: refresh,
  });
  const sync = useMutation({ mutationFn: () => api<Record<string, number>>("/knowledge/sync", { method: "POST" }), onSuccess: refresh });
  const counts = list.data?.counts ?? {};
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)} className="w-48" aria-label="Status filter">
          <option value="">All statuses</option>
          <option value="DRAFT">Draft ({counts.DRAFT ?? 0})</option>
          <option value="APPROVED">Approved ({counts.APPROVED ?? 0})</option>
          <option value="ARCHIVED">Archived ({counts.ARCHIVED ?? 0})</option>
        </Select>
        <div className="ml-auto flex gap-2">
          <Button variant="outline" onClick={() => sync.mutate()} loading={sync.isPending}><RefreshCw />Sync built-in sources</Button>
          <Button onClick={() => setUpload(true)}><Upload />Add document</Button>
        </div>
      </div>
      {sync.data && <p className="text-xs text-slate-500">Built-in sources: {sync.data.created} created, {sync.data.updated} updated, {sync.data.unchanged} unchanged.</p>}
      {setStatus.error && <ErrorState error={setStatus.error} />}
      {list.isLoading ? <Skeleton className="h-64" /> : list.error ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : !list.data?.items.length ? (
        <EmptyState icon={BookOpen} title="No documents" body="Add a document, or sync the built-in sources." />
      ) : (
        <Card className="overflow-hidden">
          <Table>
            <thead><tr><Th>Document</Th><Th>Audience</Th><Th>Status</Th><Th className="text-right">Passages</Th><Th>Updated</Th><Th className="text-right">Actions</Th></tr></thead>
            <tbody>
              {list.data.items.map((d) => (
                <tr key={d.id} data-testid="kb-row">
                  <Td>
                    <div className="font-medium text-navy-900">{d.title} {d.is_demo && <Badge tone="demo">DEMO</Badge>}</div>
                    <div className="text-xs text-slate-500">
                      {d.source_type === "SYSTEM" ? "Built-in, kept in sync automatically" : d.file_name ?? "Pasted text"} · {d.publisher}
                      {d.ingest_error && <span className="text-amber-700"> · {d.ingest_error}</span>}
                    </div>
                  </Td>
                  <Td><Badge tone={d.audience === "STAFF" ? "navy" : "info"}>{d.audience === "STAFF" ? "Staff only" : "Public"}</Badge></Td>
                  <Td><Badge tone={STATUS_TONE[d.status]}>{d.status.toLowerCase()}</Badge></Td>
                  <Td className="text-right tnum">{d.chunk_count}</Td>
                  <Td className="text-xs text-slate-500">{fmtDateTime(d.updated_at)}</Td>
                  <Td className="text-right">
                    <div className="inline-flex gap-1">
                      <Button size="sm" variant="ghost" onClick={() => setOpen(d.id)} aria-label={`Preview ${d.title}`}><Eye /></Button>
                      {d.source_type !== "SYSTEM" && d.status !== "APPROVED" && (
                        <Button size="sm" variant="outline" onClick={() => setStatus.mutate({ id: d.id, status: "APPROVED" })}><CheckCircle2 />Approve</Button>
                      )}
                      {d.source_type !== "SYSTEM" && d.status !== "ARCHIVED" && (
                        <Button size="sm" variant="ghost" onClick={() => setStatus.mutate({ id: d.id, status: "ARCHIVED" })} aria-label={`Archive ${d.title}`}><Archive /></Button>
                      )}
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
      <UploadDialog open={upload} onClose={() => setUpload(false)} onDone={refresh} />
      <PreviewDialog id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function UploadDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [title, setTitle] = useState("");
  const [publisher, setPublisher] = useState("");
  const [audience, setAudience] = useState("PUBLIC");
  const [language, setLanguage] = useState("en");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.set("title", title); fd.set("publisher", publisher); fd.set("audience", audience); fd.set("language", language);
      if (url) fd.set("source_url", url);
      if (file) fd.set("file", file); else fd.set("text", text);
      return api<Doc>("/knowledge/documents", { method: "POST", body: fd });
    },
    onSuccess: () => { onDone(); onClose(); setTitle(""); setPublisher(""); setUrl(""); setText(""); setFile(null); },
  });
  const ok = title.trim().length >= 3 && publisher.trim().length >= 2 && (file || text.trim().length >= 40);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="Add a knowledge document" description="It is indexed straight away for preview, but no assistant uses it until you approve it.">
        <div className="space-y-3">
          <Field label="Title" htmlFor="kb-title"><Input id="kb-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="e.g. Water connection: documents required" /></Field>
          <Field label="Published by" htmlFor="kb-pub" hint="The office the content comes from."><Input id="kb-pub" value={publisher} onChange={(e) => setPublisher(e.target.value)} maxLength={160} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Who may see it" htmlFor="kb-aud"><Select id="kb-aud" value={audience} onChange={(e) => setAudience(e.target.value)}><option value="PUBLIC">Public</option><option value="STAFF">Staff only</option></Select></Field>
            <Field label="Language" htmlFor="kb-lang"><Select id="kb-lang" value={language} onChange={(e) => setLanguage(e.target.value)}><option value="en">English</option><option value="pa">ਪੰਜਾਬੀ</option><option value="hi">हिन्दी</option></Select></Field>
          </div>
          <Field label="Source link" htmlFor="kb-url" optional><Input id="kb-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" /></Field>
          <Field label="File" htmlFor="kb-file" hint="PDF, DOCX, HTML, Markdown or text, up to 10 MB. Scanned PDFs need OCR first." optional>
            <label htmlFor="kb-file" className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-600 hover:border-brand-300">
              <FileUp className="size-4" />{file ? file.name : "Choose a file"}
            </label>
            <input id="kb-file" type="file" className="sr-only" accept=".pdf,.docx,.html,.htm,.md,.markdown,.txt" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          {!file && <Field label="…or paste the text" htmlFor="kb-text"><Textarea id="kb-text" rows={6} value={text} onChange={(e) => setText(e.target.value)} maxLength={200000} /></Field>}
          {m.error && <p className="text-sm text-red-600" role="alert">{m.error instanceof ApiError ? m.error.message : "Upload failed"}</p>}
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button onClick={() => m.mutate()} disabled={!ok} loading={m.isPending}><Upload />Add as draft</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function PreviewDialog({ id, onClose }: { id: string | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["knowledge-doc", id], queryFn: () => api<DocDetail>(`/knowledge/documents/${id}`), enabled: !!id });
  return (
    <Dialog open={!!id} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={q.data?.title ?? "Document"} description={q.data ? `${q.data.chunk_count} passages · ${q.data.characters.toLocaleString()} characters · ${q.data.publisher}` : undefined} className="max-w-3xl">
        {q.isLoading ? <Skeleton className="h-64" /> : (
          <div className="max-h-[60vh] space-y-2 overflow-y-auto">
            {q.data?.source_url && <p className="text-xs">Source: {q.data.source_url}</p>}
            {q.data?.chunks.map((c) => (
              <div key={c.ordinal} className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
                <div className="mb-1 flex items-center gap-2 font-medium text-navy-900">#{c.ordinal + 1} {c.heading}{c.has_embedding && <Badge tone="info">embedded</Badge>}</div>
                <p className="whitespace-pre-line text-slate-600">{c.text}</p>
              </div>
            ))}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function TestSearch() {
  const [q, setQ] = useState("");
  const [audience, setAudience] = useState("PUBLIC");
  const m = useMutation({ mutationFn: () => api<{ items: Hit[] }>("/knowledge/search", { method: "POST", body: { query: q, audience } }) });
  return (
    <div className="space-y-4">
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (q.trim().length >= 2) m.mutate(); }}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a question to see which passages the assistants would read" className="min-w-64 flex-1" aria-label="Search query" />
        <Select value={audience} onChange={(e) => setAudience(e.target.value)} className="w-44" aria-label="Search as"><option value="PUBLIC">As a resident</option><option value="STAFF">As staff</option></Select>
        <Button type="submit" loading={m.isPending}><Search />Search</Button>
      </form>
      {m.data && (m.data.items.length === 0 ? <EmptyState icon={Search} title="No approved passage matches" body="The assistants would say the knowledge base doesn't cover this." /> : (
        <ol className="space-y-2">
          {m.data.items.map((h, i) => (
            <li key={h.chunk_id} className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <span className="font-semibold text-navy-900">#{i + 1} {h.title}</span>{h.heading && h.heading !== h.title && <span>· {h.heading}</span>}
                {h.is_demo && <Badge tone="demo">DEMO</Badge>}{h.audience === "STAFF" && <Badge tone="navy">Staff only</Badge>}
                <span className="ml-auto">matched by {h.matched_by.join(" + ")} · score {h.score.toFixed(3)}</span>
              </div>
              <p className="mt-1 line-clamp-3 text-slate-700">{h.text}</p>
            </li>
          ))}
        </ol>
      ))}
    </div>
  );
}

function Quality() {
  const m = useMutation({ mutationFn: () => api<Eval>("/knowledge/evaluate", { method: "POST" }) });
  const pct = (v: number) => `${Math.round(v * 100)}%`;
  return (
    <div className="space-y-4">
      <Callout tone="slate" icon={Gauge}>Runs a fixed set of typical residents' questions through retrieval and checks whether the right document comes back. Run it after adding or archiving documents.</Callout>
      <Button onClick={() => m.mutate()} loading={m.isPending}><FlaskConical />Run retrieval check</Button>
      {m.data && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <StatusTile icon={CheckCircle2} label="Right document first" value={pct(m.data.hit_at_1)} sub={`${m.data.questions} questions · ${m.data.mode}`} tone={m.data.hit_at_1 >= 0.7 ? "good" : "warning"} />
            <StatusTile icon={CheckCircle2} label="Right document in top 3" value={pct(m.data.hit_at_3)} sub="Target: 80% or more" tone={m.data.hit_at_3 >= 0.8 ? "good" : "warning"} />
            <StatusTile icon={Gauge} label="Mean reciprocal rank" value={m.data.mrr.toFixed(2)} sub="1.00 means always first" tone="slate" />
          </div>
          <Card className="overflow-hidden"><Table>
            <thead><tr><Th>Question</Th><Th>Rank</Th><Th>Top results</Th></tr></thead>
            <tbody>{m.data.rows.map((r) => (
              <tr key={r.question}><Td>{r.question}</Td>
                <Td><Badge tone={r.rank && r.rank <= 3 ? "good" : "critical"}>{r.rank ?? "miss"}</Badge></Td>
                <Td className="text-xs text-slate-500">{r.retrieved.join(" · ")}</Td></tr>
            ))}</tbody>
          </Table></Card>
        </>
      )}
    </div>
  );
}

function Log() {
  const [channel, setChannel] = useState("");
  const q = useQuery({ queryKey: ["ai-log", channel], queryFn: () => api<{ total: number; feedback: Record<string, number>; items: Interaction[] }>("/ai/interactions", { query: { channel: channel || undefined } }) });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Select value={channel} onChange={(e) => setChannel(e.target.value)} className="w-52" aria-label="Channel">
          <option value="">All channels</option><option value="HELP">Help assistant (web)</option><option value="WHATSAPP">WhatsApp</option><option value="ASSISTANT">Mayor assistant</option>
        </Select>
        {q.data && <span className="text-xs text-slate-500">{q.data.total} answers logged · {q.data.feedback.helpful ?? 0} rated helpful · {q.data.feedback.not_helpful ?? 0} not helpful. Questions are stored with phone numbers and emails removed.</span>}
      </div>
      {q.isLoading ? <Skeleton className="h-48" /> : !q.data?.items.length ? <EmptyState icon={FlaskConical} title="No AI answers yet" /> : (
        <Card className="overflow-hidden"><Table>
          <thead><tr><Th>When</Th><Th>Channel</Th><Th>Question</Th><Th>Engine</Th><Th className="text-right">Sources</Th><Th className="text-right">Time</Th><Th>Rating</Th></tr></thead>
          <tbody>{q.data.items.map((r) => (
            <tr key={r.id}>
              <Td className="whitespace-nowrap text-xs text-slate-500">{fmtDateTime(r.created_at)}</Td>
              <Td><Badge tone="slate">{r.channel.toLowerCase()}</Badge></Td>
              <Td className="max-w-md"><p className="line-clamp-1 font-medium">{r.question}</p><p className="line-clamp-1 text-xs text-slate-500">{r.answer}</p></Td>
              <Td className="text-xs">{r.mode === "ai" ? <Badge tone="accent">{r.model ?? "AI"}</Badge> : <Badge tone="slate">rules</Badge>}</Td>
              <Td className="text-right tnum">{r.citations.length}</Td>
              <Td className="text-right text-xs tnum">{(r.latency_ms / 1000).toFixed(1)} s</Td>
              <Td>{r.helpful === null ? "—" : r.helpful ? <Badge tone="good">helpful</Badge> : <Badge tone="critical">not helpful</Badge>}</Td>
            </tr>
          ))}</tbody>
        </Table></Card>
      )}
    </div>
  );
}
