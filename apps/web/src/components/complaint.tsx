import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Camera, CheckCircle2, EyeOff, ImageOff, Star, Upload, XCircle } from "lucide-react";
import { StatusBadge } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Textarea } from "@/components/ui";
import { api, ApiError, fetchBlobUrl } from "@/lib/api";
import type { ComplaintDetail } from "@/lib/types";
import { cn, fmtDateTime } from "@/lib/utils";

export function Timeline({ items }: { items: ComplaintDetail["history"] }) {
  return (
    <ol className="relative space-y-5 border-l border-slate-200 pl-6">
      {items.map((h, i) => {
        const last = i === items.length - 1;
        return (
          <li key={h.id} className="relative">
            <span className={cn("absolute -left-[31px] top-0.5 flex size-[18px] items-center justify-center rounded-full border-2 border-white", last ? "bg-brand-600 ring-4 ring-brand-100" : "bg-slate-300")} />
            <div className="flex flex-wrap items-center gap-2">
              {h.from_status === h.to_status ? <Badge tone="slate">Update</Badge> : <StatusBadge status={h.to_status} />}
              {!h.is_public && <Badge tone="slate" className="text-[10px]"><EyeOff className="size-3" />internal</Badge>}
              <span className="text-xs text-slate-500">{fmtDateTime(h.created_at)}</span>
            </div>
            {h.note && <p className="mt-1 text-sm text-navy-800">{h.note}</p>}
            <p className="mt-0.5 text-xs text-slate-500">{h.changed_by ? h.changed_by.full_name : "System"}</p>
          </li>
        );
      })}
    </ol>
  );
}

function ProtectedImage({ url, alt }: { url: string; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let revoke: string | null = null;
    fetchBlobUrl(url).then((u) => { revoke = u; setSrc(u); }).catch(() => setFailed(true));
    return () => { if (revoke) URL.revokeObjectURL(revoke); };
  }, [url]);
  if (failed) return <div className="flex h-full items-center justify-center bg-slate-100 text-slate-400"><ImageOff className="size-5" /></div>;
  if (!src) return <div className="h-full animate-pulse bg-slate-100" />;
  return <img src={src} alt={alt} className="h-full w-full object-cover" />;
}

const KIND_LABEL: Record<string, string> = { CITIZEN_EVIDENCE: "Reported", RESOLUTION_EVIDENCE: "After work", PROGRESS: "Progress" };

export function EvidenceGallery({ items, showAnalysis = false }: { items: ComplaintDetail["attachments"]; showAnalysis?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!items.length) return <p className="text-sm text-slate-500">No photos yet.</p>;
  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {items.map((a) => (
          <figure key={a.id} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <button className="block aspect-[4/3] w-full" onClick={() => setOpen(a.url)} aria-label={`Open ${a.file_name}`}>
              <ProtectedImage url={a.url} alt={a.file_name} />
            </button>
            <figcaption className="space-y-1 px-2.5 py-2">
              <div className="flex items-center justify-between gap-2">
                <Badge tone={a.kind === "RESOLUTION_EVIDENCE" ? "good" : "slate"} className="text-[10px]">{KIND_LABEL[a.kind] ?? a.kind}</Badge>
                <span className="text-[11px] text-slate-500">{fmtDateTime(a.created_at)}</span>
              </div>
              {showAnalysis && a.ai_analysis?.quality?.warnings?.length ? (
                <p className="text-[11px] text-amber-700">⚠ {a.ai_analysis.quality.warnings.join(", ")}</p>
              ) : null}
            </figcaption>
          </figure>
        ))}
      </div>
      {open && (
        <div className="fixed inset-0 z-[1100] flex items-center justify-center bg-navy-950/80 p-6" onClick={() => setOpen(null)} role="dialog" aria-label="Photo preview">
          <div className="max-h-full max-w-4xl overflow-hidden rounded-xl bg-white"><div className="max-h-[85vh]"><ProtectedImage url={open} alt="Evidence" /></div></div>
        </div>
      )}
    </>
  );
}

export function PhotoUpload({ complaintId, kind, label, onDone }: { complaintId: string; kind: "CITIZEN_EVIDENCE" | "RESOLUTION_EVIDENCE" | "PROGRESS"; label?: string; onDone?: (c: ComplaintDetail) => void }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("kind", kind);
      return api<ComplaintDetail>(`/complaints/${complaintId}/attachments`, { method: "POST", body: fd });
    },
    onSuccess: (c) => {
      qc.setQueryData(["complaint", complaintId], c);
      toast.success("Photo uploaded");
      onDone?.(c);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : t("common.error")),
  });
  return (
    <>
      <input ref={ref} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="sr-only" data-testid={`upload-${kind}`}
        onChange={(e) => { const f = e.target.files?.[0]; if (f) m.mutate(f); e.target.value = ""; }} />
      <Button variant="outline" size="sm" loading={m.isPending} onClick={() => ref.current?.click()}>
        {kind === "CITIZEN_EVIDENCE" ? <Camera /> : <Upload />} {label ?? t("detail.addPhoto")}
      </Button>
    </>
  );
}

/* ------------------------------------------------------------------ service timeline (planned vs actual) */

type Stage = { key: string; label: string; at: string | null; due?: string | null; dueLabel?: string; note?: string | null };

export function WorkflowTracker({ c, audience = "staff" }: { c: ComplaintDetail; audience?: "citizen" | "staff" }) {
  const { t } = useTranslation();
  const w = c.workflow;
  if (!w || c.status === "REJECTED") return null;
  const by: Record<string, string> = { CITIZEN: audience === "citizen" ? t("detail.byCitizen") : t("detail.byTheCitizen"), COUNCILLOR: t("detail.byCouncillor"), COMMISSIONER: t("detail.byCommissioner") };
  const stages: Stage[] = [
    { key: "received", label: t("detail.stReceived"), at: c.created_at },
    { key: "routed", label: t("detail.stRouted"), at: c.triaged_at, note: c.department?.name ?? null },
    { key: "assigned", label: t("detail.stAssigned"), at: w.assigned_at, note: w.assigned_at ? [c.current_assignee?.full_name, w.assigned_automatically ? t("detail.auto") : null].filter(Boolean).join(" · ") || null : null },
    { key: "started", label: t("detail.stStarted"), at: w.work_started_at, due: w.start_due_at, dueLabel: t("detail.startBy") },
    { key: "completed", label: t("detail.stCompleted"), at: w.work_completed_at, due: w.resolve_due_at, dueLabel: t("detail.resolveBy") },
    {
      key: "confirmed", label: t("detail.stConfirmed"), at: w.confirmed_at,
      note: w.confirmed_at && w.confirmation_method ? by[w.confirmation_method] ?? null : null,
    },
  ];
  const current = stages.findIndex((s) => !s.at);
  const now = Date.now();
  return (
    <div>
      <ol className="space-y-0" data-testid="workflow-tracker">
        {stages.map((s, i) => {
          const done = !!s.at;
          const active = i === current;
          const late = s.due ? (done ? new Date(s.at!).getTime() > new Date(s.due).getTime() : active && now > new Date(s.due).getTime()) : false;
          return (
            <li key={s.key} className="relative flex gap-3 pb-4 last:pb-0">
              {i < stages.length - 1 && <span className={cn("absolute left-[9px] top-5 h-full w-0.5", done ? "bg-emerald-300" : "bg-slate-200")} aria-hidden />}
              <span className={cn("relative z-10 mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border-2 text-[10px] font-bold",
                done ? "border-emerald-500 bg-emerald-500 text-white" : active ? "border-brand-600 bg-white text-brand-700 ring-4 ring-brand-100" : "border-slate-300 bg-white text-slate-400")}>
                {done ? "✓" : i + 1}
              </span>
              <div className="min-w-0 flex-1 text-sm">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                  <span className={cn("font-medium", done ? "text-navy-900" : active ? "text-brand-800" : "text-slate-500")}>{s.label}</span>
                  {s.note && <span className="text-xs text-slate-500">· {s.note}</span>}
                  {late && <Badge tone="critical" className="text-[10px]">{t("detail.late")}</Badge>}
                  {active && !late && s.key === "confirmed" && c.status === "PENDING_APPROVAL" && <Badge tone="warning" className="text-[10px]">{t("detail.waiting")}</Badge>}
                </div>
                <div className="text-xs text-slate-500">
                  {s.at ? fmtDateTime(s.at) : null}
                  {s.due && <span className={cn(s.at && "ml-2")}>{s.dueLabel}: {fmtDateTime(s.due)}</span>}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
      {w.rework_count > 0 && <p className="mt-3 text-xs text-amber-800">{t("detail.rework", { n: w.rework_count })}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ completion confirmation (citizen / councillor / commissioner fallback) */

export function ConfirmCompletion({ c, audience }: { c: ComplaintDetail; audience: "citizen" | "councillor" | "commissioner" }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [mode, setMode] = useState<"yes" | "no" | null>(null);
  const [rating, setRating] = useState(0);
  const [note, setNote] = useState("");
  const m = useMutation({
    mutationFn: (done: boolean) => api<ComplaintDetail>(`/complaints/${c.id}/confirm`, {
      method: "POST",
      body: { done, note: note.trim() || null, rating: done && audience === "citizen" && rating ? rating : null },
    }),
    onSuccess: (d, done) => {
      qc.setQueryData(["complaint", c.id], d);
      void qc.invalidateQueries({ queryKey: ["complaints"] });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
      toast.success(done ? (audience === "citizen" ? t("detail.confirmThanks") : t("detail.confirmedThanksStaff")) : t("detail.notFixedSent"));
      setMode(null); setNote(""); setRating(0);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : t("common.error")),
  });
  const title = audience === "citizen" ? t("detail.confirmTitle") : t("detail.councilConfirmTitle");
  const body = audience === "citizen" ? t("detail.confirmBody") : audience === "councillor" ? t("detail.councilConfirmBody") : t("detail.commConfirmBody");
  return (
    <Card className="border-brand-300 bg-brand-50" data-testid="confirm-completion">
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent className="space-y-4 text-sm">
        <p className="text-slate-700">{body}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant={mode === "yes" ? "default" : "outline"} onClick={() => setMode("yes")}><CheckCircle2 /> {t("detail.confirmYes")}</Button>
          <Button variant={mode === "no" ? "danger" : "outline"} onClick={() => setMode("no")}><XCircle /> {t("detail.confirmNo")}</Button>
        </div>
        {mode === "yes" && (
          <div className="space-y-3">
            {audience === "citizen" && (
              <div>
                <p className="mb-1.5 text-[13px] font-medium">{t("detail.rating")} <span className="font-normal text-slate-500">({t("common.optional")})</span></p>
                <div className="flex gap-1" role="radiogroup" aria-label={t("detail.rating")}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button key={n} type="button" role="radio" aria-checked={rating === n} aria-label={`${n} star`} onClick={() => setRating(n)}>
                      <Star className={cn("size-7", n <= rating ? "fill-amber-400 text-amber-400" : "text-slate-300")} />
                    </button>
                  ))}
                </div>
              </div>
            )}
            <Textarea placeholder={t("detail.comment")} value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000} />
            <Button loading={m.isPending} onClick={() => m.mutate(true)}>{t("detail.confirmYes")}</Button>
          </div>
        )}
        {mode === "no" && (
          <div className="space-y-3">
            <Textarea aria-label={t("detail.confirmWhat")} placeholder={t("detail.confirmWhat")} value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={1000} />
            <Button variant="danger" disabled={note.trim().length < 3} loading={m.isPending} onClick={() => m.mutate(false)}>{t("detail.confirmSend")}</Button>
          </div>
        )}
        {audience === "citizen" && <p className="text-xs text-slate-500">{t("detail.confirmOthers")}</p>}
      </CardContent>
    </Card>
  );
}
