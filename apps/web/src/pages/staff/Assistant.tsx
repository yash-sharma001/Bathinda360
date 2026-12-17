import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Bot, Database, Filter, Info, ListChecks, Send, ShieldCheck, User } from "lucide-react";
import { AiModeBadge, AnswerText, Feedback, SourcesList, type Source, type ToolCall } from "@/components/ai";
import { ChartCard, GroupedBars, Legend, SERIES, TrendChart } from "@/components/charts";
import { Badge, Button, Card, CardContent, Input, PageHeader, Table, Td, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { Provenance } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

type Answer = {
  question: string; function: string; params: Record<string, unknown>; understood: boolean; answer: string; period?: string;
  filters: string[]; limitations: string[]; table: { columns: string[]; rows: (string | number | null)[][] } | null;
  chart?: { type: "bar" | "line"; x: string; series: string[]; labels?: string[]; data: Record<string, unknown>[] } | null;
  links?: { label: string; href: string }[]; suggestions?: string[]; routing: { router: string; model: string | null; fallback_reason: string | null };
  provenance?: Provenance; source: string; generated_at: string;
  mode?: "ai" | "rules"; sources?: Source[]; tool_calls?: ToolCall[]; interaction_id?: string;
  reports?: { report: string; params: Record<string, unknown>; answer?: string; period?: string; table: Answer["table"] }[];
  grounding?: { unverified_numbers?: string[]; invalid_citations_removed?: string[]; reports_used?: number };
};
type Caps = { functions: { name: string; description: string }[]; suggested_questions: string[]; router: string; model?: string | null; safety: string[] };
type Msg = { role: "user"; text: string } | { role: "assistant"; data: Answer } | { role: "error"; text: string };

export default function Assistant() {
  const caps = useQuery({ queryKey: ["assistant-caps"], queryFn: () => api<Caps>("/ai/assistant/capabilities") });
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const ask = useMutation({
    mutationFn: (question: string) => api<Answer>("/ai/assistant", { method: "POST", body: { question } }),
    onSuccess: (data) => setMsgs((m) => [...m, { role: "assistant", data }]),
    onError: (e) => setMsgs((m) => [...m, { role: "error", text: e instanceof ApiError ? e.message : "Something went wrong" }]),
  });
  // A question passed in the link (e.g. from the Mayor’s dashboard) is asked once on arrival.
  const [sp, setSp] = useSearchParams();
  const asked = useRef(false);
  useEffect(() => {
    const initial = sp.get("q");
    if (initial && !asked.current) {
      asked.current = true;
      setSp({}, { replace: true });
      submit(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, ask.isPending]);
  const submit = (text: string) => {
    const t = text.trim();
    if (t.length < 3 || ask.isPending) return;
    setMsgs((m) => [...m, { role: "user", text: t }]);
    setQ("");
    ask.mutate(t);
  };

  return (
    <div>
      <PageHeader title="AI Mayor Assistant" subtitle="Ask about complaint performance in plain language. Answers are computed from approved, read-only reports." />
      <div className="grid gap-5 xl:grid-cols-[1fr_300px]">
        <div className="flex min-h-[60vh] flex-col">
          <div className="flex-1 space-y-5">
            {msgs.length === 0 && (
              <Card><CardContent className="pt-5">
                <div className="mb-3 flex items-center gap-2 text-sm font-medium text-navy-900"><Bot className="size-5 text-brand-600" />Try a question</div>
                <div className="flex flex-wrap gap-2">
                  {caps.data?.suggested_questions.map((s) => <button key={s} onClick={() => submit(s)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-sm text-slate-700 hover:border-brand-300 hover:bg-brand-50">{s}</button>)}
                </div>
              </CardContent></Card>
            )}
            {msgs.map((m, i) => m.role === "user" ? (
              <div key={i} className="flex justify-end"><div className="flex max-w-xl items-start gap-2 rounded-2xl rounded-tr-sm bg-navy-900 px-4 py-2.5 text-sm text-white"><User className="mt-0.5 size-4 shrink-0 opacity-70" />{m.text}</div></div>
            ) : m.role === "error" ? (
              <div key={i} className="rounded-lg bg-red-50 px-4 py-2.5 text-sm text-red-700">{m.text}</div>
            ) : <AnswerCard key={i} a={m.data} onAsk={submit} />)}
            {ask.isPending && <div className="flex items-center gap-2 text-sm text-slate-500"><Bot className="size-4 animate-pulse" />{caps.data?.router === "claude-agent" ? "Thinking — running approved reports…" : "Running approved query…"}</div>}
            <div ref={end} />
          </div>
          <form className="sticky bottom-0 mt-5 flex gap-2 border-t border-slate-200 bg-slate-50/95 py-3 backdrop-blur" onSubmit={(e) => { e.preventDefault(); submit(q); }}>
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Which ward has the most overdue complaints this month?" maxLength={500} aria-label="Question" />
            <Button type="submit" disabled={q.trim().length < 3} loading={ask.isPending}><Send />Ask</Button>
          </form>
        </div>
        <aside className="space-y-4">
          <Card><CardContent className="space-y-2 pt-5 text-sm">
            <div className="flex items-center gap-1.5 font-medium text-navy-900"><ShieldCheck className="size-4 text-good-text" />How answers are produced</div>
            <ul className="list-disc space-y-1 pl-4 text-xs text-slate-600">{caps.data?.safety.map((s) => <li key={s}>{s}</li>)}</ul>
            <div className="pt-1 text-xs text-slate-500">Engine: <Badge tone={caps.data?.router === "claude-agent" ? "accent" : "slate"}>{caps.data?.router === "claude-agent" ? `AI agent · ${caps.data.model}` : caps.data?.router === "rules" ? "Keyword rules (no AI model configured)" : `LLM router: ${caps.data?.router}`}</Badge></div>
          </CardContent></Card>
          <Card><CardContent className="pt-5 text-sm">
            <div className="mb-2 font-medium text-navy-900">Approved reports</div>
            <ul className="space-y-2 text-xs text-slate-600">{caps.data?.functions.map((f) => <li key={f.name}><code className="text-[11px] text-brand-700">{f.name}</code><div>{f.description}</div></li>)}</ul>
          </CardContent></Card>
        </aside>
      </div>
    </div>
  );
}

function AnswerCard({ a, onAsk }: { a: Answer; onAsk: (q: string) => void }) {
  const chart = a.chart;
  const [cite, setCite] = useState<string | null>(null);
  const extraReports = (a.reports ?? []).slice(0, -1).filter((r) => r.table && r.table.rows.length);
  const unverified = a.grounding?.unverified_numbers ?? [];
  return (
    <div className="space-y-3">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600"><Bot className="size-4" /></div>
        <div className="min-w-0 flex-1 space-y-3">
          <AnswerText text={a.answer} onCite={setCite} />
          {a.mode && (
            <div className="flex flex-wrap items-center gap-2">
              <AiModeBadge mode={a.mode} model={a.routing.model} rulesLabel="Keyword rules" />
              {a.interaction_id && <Feedback id={a.interaction_id} />}
            </div>
          )}
          {unverified.length > 0 && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900" data-testid="unverified">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              <span>Check these figures against the tables — they were not found verbatim in the report output: <b>{unverified.join(", ")}</b></span>
            </div>
          )}
          {!a.understood && a.suggestions && (
            <div className="flex flex-wrap gap-2">{a.suggestions.slice(0, 4).map((s) => <button key={s} onClick={() => onAsk(s)} className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs hover:bg-brand-50">{s}</button>)}</div>
          )}
          {a.understood && (
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1"><Database className="size-3.5" />{a.reports && a.reports.length > 1 ? "Reports" : "Report"}: <code className="text-brand-700">{a.reports && a.reports.length ? a.reports.map((r) => r.report).join(", ") : a.function}</code></span>
              {a.period && <span>Period: {a.period.replace(/_/g, " ")}</span>}
              {a.filters.length > 0 && <span className="inline-flex items-center gap-1"><Filter className="size-3.5" />{a.filters.join(" · ")}</span>}
              <span>{a.routing.router === "llm-agent" ? "Answered by AI agent" : a.routing.router === "llm" ? `Routed by LLM (${a.routing.model})` : "Routed by keyword rules"}{a.routing.fallback_reason ? ` — ${a.routing.fallback_reason}` : ""}</span>
              {a.provenance && <span>Data as of {fmtDateTime(a.provenance.latest_record_at)}</span>}
            </div>
          )}
          {a.links && a.links.length > 0 && (
            <div className="flex flex-wrap gap-2">{a.links.map((l) => <Link key={l.href} to={l.href} className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-brand-700 hover:bg-brand-50">{l.label}</Link>)}</div>
          )}
        </div>
      </div>
      {chart && chart.data.length > 0 && a.table && (
        <ChartCard title="Supporting figures" rows={a.table.rows.map((r) => Object.fromEntries(a.table!.columns.map((c, i) => [c, r[i]])))}
          columns={a.table.columns.map((c) => ({ key: c, label: c }))} height={240}
          actions={<Legend items={chart.series.map((s, i) => ({ label: chart.labels?.[i] ?? s.replace(/_/g, " "), color: SERIES[i % SERIES.length] }))} />}>
          {chart.type === "line"
            ? <TrendChart data={chart.data} series={chart.series.map((s, i) => ({ key: s, label: s, color: SERIES[i] }))} />
            : <GroupedBars data={chart.data} categoryKey={chart.x} layout={chart.data.length > 8 && chart.x !== "ward" ? "horizontal" : "vertical"}
                series={chart.series.map((s, i) => ({ key: s, label: chart.labels?.[i] ?? s.replace(/_/g, " "), color: SERIES[i % SERIES.length] }))} />}
        </ChartCard>
      )}
      {!chart && a.table && a.table.rows.length > 0 && (
        <Card className="overflow-hidden"><div className="max-h-80 overflow-auto">
          <Table><thead><tr>{a.table.columns.map((c) => <Th key={c}>{c}</Th>)}</tr></thead>
            <tbody>{a.table.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <Td key={j} className="tnum">{v ?? "—"}</Td>)}</tr>)}</tbody></Table>
        </div></Card>
      )}
      {extraReports.map((r, ri) => (
        <Card key={ri} className="overflow-hidden">
          <div className="border-b border-slate-100 px-4 py-2 text-xs text-slate-500"><code className="text-brand-700">{r.report}</code>{r.period ? ` · ${r.period.replace(/_/g, " ")}` : ""}</div>
          <div className="max-h-64 overflow-auto"><Table><thead><tr>{r.table!.columns.map((c) => <Th key={c}>{c}</Th>)}</tr></thead>
            <tbody>{r.table!.rows.slice(0, 15).map((row, i) => <tr key={i}>{row.map((v, j) => <Td key={j} className="tnum">{v ?? "—"}</Td>)}</tr>)}</tbody></Table></div>
        </Card>
      ))}
      {a.sources && a.sources.length > 0 && <SourcesList sources={a.sources} highlight={cite} />}
      {a.tool_calls && a.tool_calls.length > 0 && (
        <details className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600" data-testid="tool-trace">
          <summary className="flex cursor-pointer items-center gap-1.5 font-medium text-navy-800"><ListChecks className="size-3.5" />How this answer was built ({a.tool_calls.length} step{a.tool_calls.length === 1 ? "" : "s"})</summary>
          <ol className="mt-2 list-decimal space-y-1 pl-5">
            {a.tool_calls.map((c, i) => (
              <li key={i} className={c.ok ? "" : "text-red-700"}>
                <code className="text-brand-700">{c.tool}</code> <span className="text-slate-400">{JSON.stringify(c.input)}</span> — {c.ok ? c.summary : `rejected (${c.summary})`}
              </li>
            ))}
          </ol>
        </details>
      )}
      {a.limitations.length > 0 && (
        <div className="flex gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
          <Info className="mt-0.5 size-3.5 shrink-0" /><ul className="space-y-0.5">{a.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>
      )}
    </div>
  );
}
