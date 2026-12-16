import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronRight, Clock, Hammer, MapPin, PlayCircle, Send, User } from "lucide-react";
import { Hero, greeting, todayLabel } from "@/components/dashboard";
import { MapView, type MapPoint } from "@/components/MapView";
import { DemoTag, PriorityBadge, StatusBadge } from "@/components/domain";
import { DutyToggle } from "@/components/workflow";
import { Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ComplaintListItem, Page } from "@/lib/types";
import { cn, hoursLabel } from "@/lib/utils";

const PRIORITY_STRIP: Record<string, string> = { CRITICAL: "bg-critical", HIGH: "bg-serious", MEDIUM: "bg-warning", LOW: "bg-slate-300" };

function dueText(c: ComplaintListItem) {
  if (c.status === "ASSIGNED" && c.start_due_at) {
    const s = (new Date(c.start_due_at).getTime() - Date.now()) / 36e5;
    return s < 0 ? `start ${hoursLabel(-s)} late` : `start within ${hoursLabel(s)}`;
  }
  if (!c.sla_due_at) return "No SLA";
  const h = (new Date(c.sla_due_at).getTime() - Date.now()) / 36e5;
  return h < 0 ? `${hoursLabel(-h)} overdue` : `due in ${hoursLabel(h)}`;
}

export default function FieldHome() {
  const { user } = useAuth();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ["complaints", "field-day"],
    queryFn: () => api<Page<ComplaintListItem>>("/complaints", { query: { status: ["ASSIGNED", "IN_PROGRESS", "REOPENED", "PENDING_APPROVAL"], sort: "sla_due_at", page_size: 100 } }),
    refetchInterval: 60_000,
  });
  const items = q.data?.items ?? [];
  const toStart = items.filter((c) => c.status === "ASSIGNED" || c.status === "REOPENED");
  const working = items.filter((c) => c.status === "IN_PROGRESS");
  const sent = items.filter((c) => c.status === "PENDING_APPROVAL");
  const active = [...items.filter((c) => c.status !== "PENDING_APPROVAL")].sort((a, b) => Number(b.is_overdue) - Number(a.is_overdue));
  const overdue = items.filter((c) => c.is_overdue && c.status !== "PENDING_APPROVAL").length;
  const points: MapPoint[] = useMemo(() => active.filter((c) => c.latitude != null).map((c) => ({
    id: c.id, lat: c.latitude!, lng: c.longitude!, color: c.is_overdue ? "#dc3c3d" : c.status === "IN_PROGRESS" ? "#2456d6" : "#f2a600",
    title: `${c.reference_no} · ${c.title}`, onClick: () => nav(`/app/complaints/${c.id}`),
  })), [active, nav]);

  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;

  return (
    <div className="mx-auto max-w-5xl">
      <Hero variant="field" className="mx-0 mt-0 rounded-3xl md:mx-0 md:mt-0">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-300">My day · {user?.department?.name}</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">{greeting()}, {user?.full_name.split(" ")[0]}</h1>
        <p className="text-sm text-navy-200">{todayLabel()}</p>
        <div className="mt-4"><DutyToggle /></div>
        <div className="mt-5 grid grid-cols-3 gap-2 sm:gap-3">
          {[
            { label: "To start", n: toStart.length, icon: PlayCircle, c: "text-amber-300" },
            { label: "In progress", n: working.length, icon: Hammer, c: "text-sky-300" },
            { label: "Awaiting confirmation", n: sent.length, icon: Send, c: "text-emerald-300" },
          ].map((s) => (
            <div key={s.label} className="rounded-2xl bg-white/[0.06] p-3 sm:p-4">
              <s.icon className={cn("size-5", s.c)} />
              <p className="tnum mt-2 text-3xl font-semibold leading-none">{q.data ? s.n : "–"}</p>
              <p className="mt-1 text-xs text-navy-200">{s.label}</p>
            </div>
          ))}
        </div>
        {overdue > 0 && <p className="mt-4 rounded-xl bg-red-500/15 px-3 py-2 text-sm text-red-200"><Clock className="mr-1.5 inline size-4" />{overdue} of your jobs {overdue === 1 ? "is" : "are"} past the SLA — start with {overdue === 1 ? "it" : "those"}.</p>}
      </Hero>

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wider text-slate-500">Jobs, most urgent first</h2>
          {!q.data ? <div className="space-y-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />)}</div>
            : active.length === 0 ? <Card><EmptyState icon={CheckCircle2} title="No open jobs" body="While you are on duty, new complaints are assigned to you automatically and appear here." /></Card> : (
            <ul className="space-y-2.5">
              {active.map((c) => (
                <li key={c.id}>
                  <Link to={`/app/complaints/${c.id}`} className="group flex overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[var(--shadow-card)] transition hover:border-brand-300">
                    <span className={cn("w-1.5 shrink-0", PRIORITY_STRIP[c.priority])} aria-hidden />
                    <span className="flex min-w-0 flex-1 items-center gap-3 p-3.5">
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-1.5 text-[15px] font-medium text-navy-900"><span className="truncate">{c.title}</span>{c.is_demo && <DemoTag />}</span>
                        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-slate-500">
                          <span>{c.reference_no}</span>
                          {c.ward && <span className="inline-flex items-center gap-0.5"><MapPin className="size-3" />Ward {c.ward.number}</span>}
                          <span className={cn("font-medium", c.is_overdue || dueText(c).includes("late") ? "text-red-700" : "text-slate-600")}>{dueText(c)}</span>
                        </span>
                        {(c.citizen_name || c.address_text) && (
                          <span className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-slate-600">
                            {c.citizen_name && <span className="inline-flex items-center gap-1"><User className="size-3" />{c.citizen_name}</span>}
                            {c.address_text && <span className="inline-flex min-w-0 items-center gap-1"><MapPin className="size-3 shrink-0" /><span className="truncate">{c.address_text}{c.landmark ? ` (near ${c.landmark})` : ""}</span></span>}
                          </span>
                        )}
                        <span className="mt-2 flex items-center gap-1.5"><StatusBadge status={c.status as never} /><PriorityBadge priority={c.priority as never} /></span>
                      </span>
                      <ChevronRight className="size-5 text-slate-300 group-hover:text-brand-600" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {sent.length > 0 && (
            <p className="mt-4 text-sm text-slate-500">{sent.length} job{sent.length === 1 ? "" : "s"} marked done, waiting for the citizen or ward councillor to confirm. You can send them a reminder from the job page. <Link to="/app/complaints?view=awaiting" className="font-medium text-brand-700 hover:underline">See them</Link></p>
          )}
        </div>
        <Card className="h-fit lg:sticky lg:top-24 lg:col-span-2">
          <CardHeader><CardTitle>Today’s route</CardTitle><span className="text-xs text-slate-500">{points.length} located jobs</span></CardHeader>
          <CardContent><MapView points={points} height={360} cluster={false} /></CardContent>
        </Card>
      </div>
    </div>
  );
}
