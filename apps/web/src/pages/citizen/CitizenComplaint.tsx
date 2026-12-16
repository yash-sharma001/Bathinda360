import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, MapPin, Star, ThumbsDown, ThumbsUp, UserCheck } from "lucide-react";
import { ConfirmCompletion, EvidenceGallery, PhotoUpload, Timeline, WorkflowTracker } from "@/components/complaint";
import { MapView } from "@/components/MapView";
import { DemoTag, StatusBadge } from "@/components/domain";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, ErrorState, Skeleton, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { ComplaintDetail } from "@/lib/types";
import { cn, fmtDateTime, localName } from "@/lib/utils";

function FeedbackForm({ c }: { c: ComplaintDetail }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [satisfied, setSatisfied] = useState<boolean | null>(null);
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const m = useMutation({
    mutationFn: () => api<ComplaintDetail>(`/complaints/${c.id}/feedback`, { method: "POST", body: { rating, satisfied, comment: comment || null } }),
    onSuccess: (d) => { qc.setQueryData(["complaint", c.id], d); void qc.invalidateQueries({ queryKey: ["complaints"] }); toast.success(t("detail.thanks")); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : t("common.error")),
  });
  return (
    <Card className="border-brand-200 bg-brand-50/40">
      <CardHeader><CardTitle>{t("detail.feedbackTitle")}</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2">
          <Button variant={satisfied === true ? "default" : "outline"} onClick={() => setSatisfied(true)}><ThumbsUp /> {t("detail.satisfied")}</Button>
          <Button variant={satisfied === false ? "danger" : "outline"} onClick={() => setSatisfied(false)}><ThumbsDown /> {t("detail.notSatisfied")}</Button>
        </div>
        <div>
          <p className="mb-1.5 text-[13px] font-medium">{t("detail.rating")}</p>
          <div className="flex gap-1" role="radiogroup" aria-label={t("detail.rating")}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} role="radio" aria-checked={rating === n} aria-label={`${n} star`} onClick={() => setRating(n)}>
                <Star className={cn("size-7", n <= rating ? "fill-amber-400 text-amber-400" : "text-slate-300")} />
              </button>
            ))}
          </div>
        </div>
        <Textarea placeholder={t("detail.comment")} value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={1000} />
        <Button disabled={satisfied === null || rating === 0} loading={m.isPending} onClick={() => m.mutate()}>{t("detail.sendFeedback")}</Button>
      </CardContent>
    </Card>
  );
}

export default function CitizenComplaint() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["complaint", id], queryFn: () => api<ComplaintDetail>(`/complaints/${id}`) });
  const c = q.data;
  if (q.error) return <div className="mx-auto max-w-4xl px-4 py-10"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div>;
  if (!c) return <div className="mx-auto max-w-4xl space-y-4 px-4 py-10"><Skeleton className="h-10 w-1/2" /><Skeleton className="h-64" /></div>;
  const officer = c.current_assignee;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 md:px-6">
      <Link to="/citizen" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-navy-800"><ArrowLeft className="size-4" />{t("nav.citizenHome")}</Link>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm text-slate-500">{c.reference_no}</span>
        <StatusBadge status={c.status} />
        {c.is_demo && <DemoTag />}
      </div>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight">{c.title}</h1>

      {(officer || ["SUBMITTED", "REOPENED"].includes(c.status)) && <div className={`mt-4 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm ${officer ? "border-brand-200 bg-brand-50" : "border-slate-200 bg-slate-50"}`} data-testid="assigned-officer">
        <span className={`flex size-9 shrink-0 items-center justify-center rounded-full ${officer ? "bg-brand-600 text-white" : "bg-slate-200 text-slate-500"}`}><UserCheck className="size-5" /></span>
        {officer ? (
          <div><div className="text-xs text-slate-500">{t("detail.assignedTo")}</div>
            <div className="font-semibold text-navy-900">{officer.full_name}{officer.designation ? <span className="font-normal text-slate-600"> · {officer.designation}</span> : null}</div>
            </div>
        ) : <div className="text-slate-600">{t("detail.notAssignedYet")}</div>}
      </div>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          {c.allowed_actions.includes("confirm_completion") && <ConfirmCompletion c={c} audience="citizen" />}
          {"feedback" in c && c.allowed_actions.includes("feedback") && <FeedbackForm c={c} />}
          {c.feedback && (
            <Card className="p-4 text-sm">
              <p className="font-medium">Your feedback</p>
              <p className="mt-1 flex items-center gap-1">{Array.from({ length: c.feedback.rating }).map((_, i) => <Star key={i} className="size-4 fill-amber-400 text-amber-400" />)} <span className="ml-2 text-slate-500">{c.feedback.satisfied ? "Resolved" : "Not resolved"}</span></p>
              {c.feedback.comment && <p className="mt-1 text-slate-600">{c.feedback.comment}</p>}
            </Card>
          )}
          <Card>
            <CardHeader><CardTitle>{t("detail.timeline")}</CardTitle></CardHeader>
            <CardContent><Timeline items={c.history} /></CardContent>
          </Card>
          {c.comments.length > 0 && (
            <Card>
              <CardHeader><CardTitle>{t("detail.updates")}</CardTitle></CardHeader>
              <CardContent className="space-y-3">
                {c.comments.map((m) => (
                  <div key={m.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                    <p>{m.body}</p>
                    <p className="mt-1 text-xs text-slate-500">{m.author.full_name} · {fmtDateTime(m.created_at)}</p>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>{t("detail.evidence")}</CardTitle>
              {c.allowed_actions.includes("upload_citizen_evidence") && <PhotoUpload complaintId={c.id} kind="CITIZEN_EVIDENCE" />}
            </CardHeader>
            <CardContent><EvidenceGallery items={c.attachments} /></CardContent>
          </Card>
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>{t("detail.service")}</CardTitle></CardHeader>
            <CardContent><WorkflowTracker c={c} audience="citizen" /></CardContent>
          </Card>
          <Card className="p-5 text-sm">
            <dl className="space-y-3">
              <div><dt className="text-xs text-slate-500">{t("common.category")}</dt><dd className="font-medium">{c.category ? localName(c.category) : "Under review"}</dd></div>
              <div><dt className="text-xs text-slate-500">{t("common.department")}</dt><dd>{c.department?.name ?? "—"}</dd></div>
              <div><dt className="text-xs text-slate-500">{t("common.ward")}</dt><dd>{c.ward ? <>{c.ward.name} {c.ward.is_demo && <Badge tone="demo" className="ml-1 text-[10px]">DEMO</Badge>}</> : "—"}</dd></div>
              <div><dt className="text-xs text-slate-500">{t("detail.reportedOn")}</dt><dd>{fmtDateTime(c.created_at)}</dd></div>
              <div><dt className="text-xs text-slate-500">{t("detail.slaDue")}</dt><dd>{fmtDateTime(c.sla_due_at)}</dd></div>
              {officer && <div><dt className="text-xs text-slate-500">{t("detail.assignedTo")}</dt><dd className="flex items-center gap-1.5"><UserCheck className="size-4 text-brand-600" />{officer.full_name}</dd></div>}
            </dl>
            <p className="mt-4 whitespace-pre-line border-t border-slate-100 pt-4 text-slate-700">{c.description}</p>
            {c.address_text && <p className="mt-3 flex items-start gap-1.5 text-slate-500"><MapPin className="mt-0.5 size-4" />{c.address_text}</p>}
          </Card>
          {c.latitude && c.longitude && <MapView picked={[c.latitude, c.longitude]} cluster={false} height={240} />}
        </div>
      </div>
    </div>
  );
}
