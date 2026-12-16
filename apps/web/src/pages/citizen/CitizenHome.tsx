import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CheckCircle2, ChevronRight, ClipboardList, MessageSquareHeart, Plus } from "lucide-react";
import { StatTile } from "@/components/charts";
import { StatusBadge } from "@/components/domain";
import { Button, Card, CardHeader, CardTitle, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ComplaintListItem, Page } from "@/lib/types";
import { localName, relTime } from "@/lib/utils";

export default function CitizenHome() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["complaints", "mine"], queryFn: () => api<Page<ComplaintListItem>>("/complaints", { query: { page_size: 50 } }) });
  const items = q.data?.items ?? [];
  const open = items.filter((c) => ["SUBMITTED", "ASSIGNED", "IN_PROGRESS", "PENDING_APPROVAL", "REOPENED"].includes(c.status)).length;
  const resolved = items.filter((c) => ["RESOLVED", "CLOSED"].includes(c.status)).length;
  const awaiting = items.filter((c) => c.status === "RESOLVED");

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 md:px-6">
      <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{t("citizen.welcome", { name: user?.full_name.split(" ")[0] })}</h1>
          <p className="mt-1 text-slate-500">{t("citizen.subtitle")}</p>
        </div>
        <Button asChild size="lg"><Link to="/citizen/report"><Plus /> {t("nav.newComplaint")}</Link></Button>
      </div>

      <div className="grid grid-cols-3 gap-2 sm:gap-4">
        <StatTile label={t("citizen.open")} value={q.isLoading ? "…" : open} icon={ClipboardList} />
        <StatTile label={t("citizen.resolved")} value={q.isLoading ? "…" : resolved} icon={CheckCircle2} tone="good" />
        <StatTile label={t("citizen.awaitingFeedback")} value={q.isLoading ? "…" : awaiting.length} icon={MessageSquareHeart} tone="warning" />
      </div>

      {awaiting.length > 0 && (
        <Card className="mt-6 border-emerald-200 bg-emerald-50/60 p-4">
          {awaiting.map((c) => (
            <div key={c.id} className="flex items-center justify-between gap-3">
              <p className="text-sm text-navy-800"><span className="font-semibold">{c.reference_no}</span> — {c.title}</p>
              <Button asChild size="sm"><Link to={`/citizen/complaints/${c.id}`}>{t("citizen.rateNow")}</Link></Button>
            </div>
          ))}
        </Card>
      )}

      <Card className="mt-6">
        <CardHeader><CardTitle>{t("citizen.recent")}</CardTitle></CardHeader>
        {q.error && <div className="px-5 pb-5"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div>}
        {q.isLoading && <div className="space-y-2 px-5 pb-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>}
        {!q.isLoading && items.length === 0 && <div className="px-5 pb-5"><EmptyState icon={ClipboardList} title={t("citizen.none")} action={<Button asChild><Link to="/citizen/report">{t("nav.newComplaint")}</Link></Button>} /></div>}
        <ul className="divide-y divide-slate-100">
          {items.map((c) => (
            <li key={c.id}>
              <Link to={`/citizen/complaints/${c.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-slate-50">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-slate-500">{c.reference_no}</span>
                    <StatusBadge status={c.status} />
                  </div>
                  <p className="mt-1 truncate font-medium text-navy-900">{c.title}</p>
                  <p className="text-xs text-slate-500">{c.category ? localName(c.category) : "Awaiting review"} · {c.ward ? c.ward.name : "—"} · {relTime(c.created_at)}</p>
                </div>
                <ChevronRight className="size-4 text-slate-400" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
