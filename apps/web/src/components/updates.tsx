import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle, CalendarDays, CloudRain, Droplets, ExternalLink, HardHat, HeartPulse, Lightbulb, Megaphone, Route, Siren, Trash2,
} from "lucide-react";
import { Badge, Card } from "@/components/ui";
import { api } from "@/lib/api";
import type { CityUpdate, CityUpdatePage, UpdateSeverity } from "@/lib/types";
import { cn, fmtDateTime, relTime } from "@/lib/utils";

export const CATEGORY_ICON: Record<string, React.ElementType> = {
  WATER: Droplets, SANITATION: Trash2, ROADS_TRAFFIC: Route, POWER_STREETLIGHT: Lightbulb, HEALTH: HeartPulse,
  WEATHER_SAFETY: CloudRain, EVENT: CalendarDays, PROJECT: HardHat, GENERAL: Megaphone,
};

const SEVERITY: Record<UpdateSeverity, { label: string; tone: "slate" | "warning" | "critical"; rail: string; icon: string }> = {
  INFO: { label: "Information", tone: "slate", rail: "bg-slate-300", icon: "bg-slate-100 text-navy-700" },
  ADVISORY: { label: "Advisory", tone: "warning", rail: "bg-amber-400", icon: "bg-amber-50 text-amber-700" },
  URGENT: { label: "Urgent", tone: "critical", rail: "bg-critical", icon: "bg-red-50 text-red-700" },
};

export function SeverityBadge({ severity }: { severity: UpdateSeverity }) {
  const s = SEVERITY[severity];
  return <Badge tone={s.tone}>{severity === "URGENT" && <AlertTriangle className="size-3" />}{s.label}</Badge>;
}

export function scopeLabel(u: Pick<CityUpdate, "ward">) {
  return u.ward ? `Ward ${String(u.ward.number).padStart(2, "0")} · ${u.ward.name}` : "All of Bathinda";
}

/** One update in a feed. Severity is carried by label + icon + rail, never colour alone. */
export function UpdateCard({ u, compact = false, to, actions }: { u: CityUpdate; compact?: boolean; to?: string; actions?: React.ReactNode }) {
  const Icon = CATEGORY_ICON[u.category] ?? Megaphone;
  const s = SEVERITY[u.severity];
  const body = (
    <Card className={cn("relative overflow-hidden p-4 pl-5 transition", to && "hover:border-brand-300 hover:shadow-md", u.status === "WITHDRAWN" && "opacity-70")}>
      <span className={cn("absolute inset-y-0 left-0 w-1", s.rail)} aria-hidden />
      <div className="flex gap-3">
        <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-xl", s.icon)}><Icon className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <SeverityBadge severity={u.severity} />
            <Badge tone="info">{u.category_label}</Badge>
            <Badge tone="slate">{scopeLabel(u)}</Badge>
            {u.status === "WITHDRAWN" && <Badge tone="slate">Withdrawn</Badge>}
            {u.status === "PUBLISHED" && !u.active && <Badge tone="slate">Expired</Badge>}
            {u.is_demo && <Badge tone="demo">DEMO</Badge>}
          </div>
          <p className="mt-1.5 font-semibold leading-snug text-navy-900">{u.title}</p>
          <p className={cn("mt-1 whitespace-pre-line text-sm text-slate-600", compact && "line-clamp-2")}>{u.body}</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            <span className="font-medium text-navy-800">{u.issuer}</span>
            <span title={fmtDateTime(u.published_at)}>{relTime(u.published_at)}</span>
            {u.valid_until && u.active && <span>Valid until {fmtDateTime(u.valid_until)}</span>}
            {u.link_url && !compact && (
              <a href={u.link_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-brand-700 hover:underline" onClick={(e) => e.stopPropagation()}>
                Official link <ExternalLink className="size-3" />
              </a>
            )}
          </div>
          {actions && <div className="mt-3">{actions}</div>}
        </div>
      </div>
    </Card>
  );
  return to ? <Link to={to} className="block">{body}</Link> : body;
}

/** Red bar for active city-wide URGENT alerts. Shown on public pages; hidden in print. */
export function UrgentAlertBar() {
  const q = useQuery({
    queryKey: ["public", "updates", "urgent"],
    queryFn: () => api<CityUpdatePage>("/public/announcements", { query: { severity: "URGENT", page_size: 1 } }),
    refetchInterval: 120_000,
  });
  const alerts = q.data?.urgent_citywide ?? [];
  if (!alerts.length) return null;
  const a = alerts[0];
  return (
    <div className="no-print bg-critical text-white" role="region" aria-label="Urgent city alert">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2 text-sm md:px-6">
        <Siren className="size-4 shrink-0" />
        <p className="min-w-0 flex-1 truncate"><b>Urgent:</b> {a.title}{a.is_demo ? " — fictional demo alert" : ""}</p>
        <Link to={`/info/updates/${a.id}`} className="shrink-0 font-semibold underline underline-offset-2">Read</Link>
      </div>
    </div>
  );
}
