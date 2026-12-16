import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Siren } from "lucide-react";
import { Callout, ErrorState, Skeleton } from "@/components/ui";
import { UpdateCard } from "@/components/updates";
import { api } from "@/lib/api";
import type { CityUpdate } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

export default function UpdateDetail() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["public", "update", id], queryFn: () => api<CityUpdate>(`/public/announcements/${id}`) });
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 md:px-6">
      <Link to="/info" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-navy-800"><ArrowLeft className="size-4" />Bathinda Info Center</Link>
      {q.error ? <ErrorState error={q.error} /> : !q.data ? <Skeleton className="h-48" /> : (
        <>
          {q.data.status === "WITHDRAWN" && (
            <Callout tone="slate" className="mb-4" title="This update was withdrawn">
              The issuing office withdrew it{q.data.withdrawn_at ? ` on ${fmtDateTime(q.data.withdrawn_at)}` : ""}. Please disregard it.
            </Callout>
          )}
          <UpdateCard u={q.data} />
          {q.data.severity === "URGENT" && q.data.status === "PUBLISHED" && (
            <Callout tone="warning" icon={Siren} className="mt-4" title="In an emergency, call 112">Bathinda 360 is not an emergency service.</Callout>
          )}
          {q.data.is_demo && <p className="mt-4 text-xs text-slate-500">This is a fictional demo update. It is not an official notice of the Municipal Corporation Bathinda.</p>}
        </>
      )}
    </div>
  );
}
