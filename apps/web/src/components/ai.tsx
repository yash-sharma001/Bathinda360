import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, Bot, ExternalLink, MessageCircleQuestion, Send, Sparkles, ThumbsDown, ThumbsUp, User, X } from "lucide-react";
import { Badge, Button, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

export type Source = {
  id: string; title: string; section?: string | null; publisher: string; url?: string | null; document_id: string; chunk_id: string;
  is_demo: boolean; excerpt: string;
};
export type ToolCall = { tool: string; input: Record<string, unknown>; ok: boolean; summary: string };
export type HelpAnswer = {
  interaction_id: string; question: string; answer: string; mode: "ai" | "rules"; model: string | null; sources: Source[];
  notes: string[]; tool_calls: ToolCall[]; grounding: Record<string, unknown>; generated_at: string;
};
export type AiStatus = {
  generation: { enabled: boolean; provider: string | null; model: string | null };
  retrieval: { mode: "hybrid" | "full-text"; embedding_model: string | null };
  knowledge: { approved_documents: number; passages: number };
  public_help: boolean;
};

export function useAiStatus() {
  return useQuery({ queryKey: ["ai-status"], queryFn: () => api<AiStatus>("/ai/status"), staleTime: 60_000 });
}

export function AiModeBadge({ mode, model, rulesLabel = "Document search" }: { mode: "ai" | "rules"; model?: string | null; rulesLabel?: string }) {
  return mode === "ai"
    ? <Badge tone="accent" title={model ?? undefined}><Sparkles className="size-3" />AI answer{model ? ` · ${model}` : ""}</Badge>
    : <Badge tone="slate" title="No AI model connected, or it was unavailable">{rulesLabel}</Badge>;
}

/** Answer text with [S1]-style citations rendered as small source chips. */
export function AnswerText({ text, onCite, className }: { text: string; onCite?: (id: string) => void; className?: string }) {
  const parts = text.split(/(\[S\d+(?:\s*,\s*S\d+)*\])/g);
  return (
    <p className={cn("whitespace-pre-line text-[15px] leading-relaxed text-navy-950", className)}>
      {parts.map((p, i) => {
        const m = p.match(/^\[(S\d+(?:\s*,\s*S\d+)*)\]$/);
        if (!m) return <Fragment key={i}>{p.replace(/\*\*(.+?)\*\*/g, "$1")}</Fragment>;
        return m[1].split(/\s*,\s*/).map((id) => (
          <button key={`${i}-${id}`} type="button" onClick={() => onCite?.(id)} aria-label={`Source ${id}`}
            className="mx-0.5 inline-flex -translate-y-0.5 items-center rounded bg-brand-100 px-1 text-[10px] font-semibold text-brand-800 hover:bg-brand-200">
            {id}
          </button>
        ));
      })}
    </p>
  );
}

export function SourcesList({ sources, highlight }: { sources: Source[]; highlight?: string | null }) {
  if (!sources.length) return null;
  return (
    <div className="space-y-1.5" data-testid="ai-sources">
      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500"><BookOpen className="size-3.5" />Sources</p>
      <ol className="space-y-1.5">
        {sources.map((s) => {
          const internal = s.url?.startsWith("/");
          const title = <>{s.title}{s.section && s.section !== s.title ? <span className="font-normal text-slate-500"> · {s.section}</span> : null}</>;
          return (
            <li key={s.id} id={`src-${s.chunk_id}`} className={cn("rounded-lg border bg-white px-3 py-2 text-xs transition",
              highlight === s.id ? "border-brand-400 ring-2 ring-brand-100" : "border-slate-200")}>
              <div className="flex items-start gap-2">
                <span className="mt-px rounded bg-brand-100 px-1 text-[10px] font-semibold text-brand-800">{s.id}</span>
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-navy-900">
                    {s.url ? (internal
                      ? <Link to={s.url} className="hover:underline">{title}</Link>
                      : <a href={s.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">{title}<ExternalLink className="size-3" /></a>)
                      : title}
                    {s.is_demo && <Badge tone="demo" className="ml-1.5">DEMO</Badge>}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-slate-600">{s.excerpt}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">{s.publisher}</p>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

export function Feedback({ id }: { id: string }) {
  const [sent, setSent] = useState<boolean | null>(null);
  const m = useMutation({
    mutationFn: (helpful: boolean) => api(`/ai/interactions/${id}/feedback`, { method: "POST", body: { helpful } }),
    onSuccess: (_d, helpful) => setSent(helpful),
  });
  if (sent !== null) return <span className="text-xs text-slate-500">Thanks for the feedback.</span>;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-slate-500">
      Was this helpful?
      <button type="button" aria-label="Helpful" className="rounded p-1 hover:bg-slate-100" onClick={() => m.mutate(true)}><ThumbsUp className="size-3.5" /></button>
      <button type="button" aria-label="Not helpful" className="rounded p-1 hover:bg-slate-100" onClick={() => m.mutate(false)}><ThumbsDown className="size-3.5" /></button>
    </span>
  );
}

const HELP_SUGGESTIONS = [
  "How do I pay property tax?",
  "How long does a streetlight repair take?",
  "What happens after I report a complaint?",
  "Who can see my phone number?",
  "Which department handles garbage collection?",
];

type Msg = { role: "user"; text: string } | { role: "bot"; data: HelpAnswer } | { role: "error"; text: string };

/** Help assistant chat: answers only from approved knowledge documents, with sources. */
export function HelpChat({ compact = false }: { compact?: boolean }) {
  const status = useAiStatus();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [cite, setCite] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const ask = useMutation({
    mutationFn: (question: string) => api<HelpAnswer>("/ai/help", { method: "POST", body: { question } }),
    onSuccess: (data) => setMsgs((m) => [...m, { role: "bot", data }]),
    onError: (e) => setMsgs((m) => [...m, { role: "error", text: e instanceof ApiError ? e.message : "Something went wrong" }]),
  });
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [msgs, ask.isPending]);
  const submit = (text: string) => {
    const t = text.trim();
    if (t.length < 3 || ask.isPending) return;
    setMsgs((m) => [...m, { role: "user", text: t }]);
    setQ("");
    ask.mutate(t);
  };
  const s = status.data;
  return (
    <div className={cn("flex flex-col", compact ? "h-full" : "min-h-[420px]")} data-testid="help-chat">
      <div className={cn("flex-1 space-y-4 overflow-y-auto", compact && "px-4 py-3")}>
        {msgs.length === 0 && (
          <div className="space-y-3">
            <div className="flex items-start gap-3">
              <div className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600"><Bot className="size-4" /></div>
              <div className="text-sm text-slate-700">
                <p className="font-medium text-navy-900">Ask about city services and how Bathinda 360 works.</p>
                <p className="mt-1 text-slate-500">Answers come only from documents approved by officials, with sources. English, ਪੰਜਾਬੀ or हिन्दी.</p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {HELP_SUGGESTIONS.slice(0, compact ? 3 : 5).map((x) => (
                <button key={x} type="button" onClick={() => submit(x)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-xs text-slate-700 hover:border-brand-300 hover:bg-brand-50">{x}</button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) => m.role === "user" ? (
          <div key={i} className="flex justify-end"><div className="flex max-w-[85%] items-start gap-2 rounded-2xl rounded-tr-sm bg-navy-900 px-3.5 py-2 text-sm text-white"><User className="mt-0.5 size-4 shrink-0 opacity-70" />{m.text}</div></div>
        ) : m.role === "error" ? (
          <div key={i} className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{m.text}</div>
        ) : (
          <div key={i} className="space-y-2.5" data-testid="help-answer">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600"><Bot className="size-4" /></div>
              <div className="min-w-0 flex-1 space-y-2">
                <AnswerText text={m.data.answer} onCite={setCite} className={compact ? "text-sm" : undefined} />
                <div className="flex flex-wrap items-center gap-2">
                  <AiModeBadge mode={m.data.mode} model={compact ? null : m.data.model} />
                  <Feedback id={m.data.interaction_id} />
                </div>
                {m.data.notes.map((n) => <p key={n} className="text-xs text-slate-500">{n}</p>)}
              </div>
            </div>
            <div className="pl-11"><SourcesList sources={m.data.sources} highlight={cite} /></div>
          </div>
        ))}
        {ask.isPending && <div className="flex items-center gap-2 text-sm text-slate-500"><Bot className="size-4 animate-pulse" />Searching approved documents…</div>}
        <div ref={end} />
      </div>
      <form className={cn("mt-3 flex gap-2", compact && "border-t border-slate-200 px-3 py-3")} onSubmit={(e) => { e.preventDefault(); submit(q); }}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask a question…" maxLength={500} aria-label="Your question" />
        <Button type="submit" disabled={q.trim().length < 3} loading={ask.isPending} aria-label="Ask"><Send /></Button>
      </form>
      {!compact && s && (
        <p className="mt-2 text-[11px] text-slate-400">
          {s.generation.enabled ? `AI model: ${s.generation.model}.` : "AI model not connected: answers quote the most relevant approved passages."}{" "}
          Search: {s.retrieval.mode === "hybrid" ? "semantic + full-text" : "full-text"} over {s.knowledge.approved_documents} approved documents.
          Don't share personal details here; in an emergency call 112.
        </p>
      )}
    </div>
  );
}

/** Floating "Ask" button on public and citizen pages. */
export function HelpLauncher() {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  if (loc.pathname.startsWith("/info") && new URLSearchParams(loc.search).get("tab") === "ask") return null;
  return (
    <>
      {open && (
        <div role="dialog" aria-label="Help assistant"
          className="fixed bottom-[calc(5.5rem+env(safe-area-inset-bottom))] right-3 z-[900] flex h-[min(560px,70vh)] w-[min(400px,calc(100vw-1.5rem))] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-2xl lg:bottom-6 lg:right-6">
          <div className="flex items-center justify-between bg-navy-950 px-4 py-3 text-white">
            <div className="flex items-center gap-2 text-sm font-semibold"><MessageCircleQuestion className="size-4" />Ask Bathinda 360</div>
            <button type="button" onClick={() => setOpen(false)} aria-label="Close help" className="rounded p-1 hover:bg-white/10"><X className="size-4" /></button>
          </div>
          <div className="min-h-0 flex-1"><HelpChat compact /></div>
        </div>
      )}
      {!open && (
        <button type="button" onClick={() => setOpen(true)} data-testid="help-launcher"
          className="fixed bottom-[calc(5.5rem+env(safe-area-inset-bottom))] right-3 z-[900] inline-flex items-center gap-2 rounded-full bg-brand-600 px-4 py-3 text-sm font-semibold text-white shadow-lg hover:bg-brand-700 lg:bottom-6 lg:right-6">
          <MessageCircleQuestion className="size-5" />Ask
        </button>
      )}
    </>
  );
}
