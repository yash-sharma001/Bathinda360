import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertOctagon, AlertTriangle, ArrowDown, ArrowRight, ArrowUp, CheckCircle2, CircleDashed, Clock, Database, FlaskConical, Info, Loader, PauseCircle, RotateCcw, XCircle } from "lucide-react";
import { Badge, Button, Dialog, DialogContent } from "@/components/ui";
import { cn, fmtDateTime, relTime } from "@/lib/utils";
import type { Priority, Provenance, Status } from "@/lib/types";
import { BATHINDA_CITY, BATHINDA_OUTLINE, PITCH } from "@/lib/brand";

/** Brand mark: Bathinda district outline on saffron, with the city marked. */
export function BathindaMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 100" className={cn("size-8 shrink-0", className)} aria-hidden>
      <rect width="100" height="100" rx="24" fill="#f26a1b" />
      <path d={BATHINDA_OUTLINE} fill="#fff" stroke="#fff" strokeWidth="2" strokeLinejoin="round" />
      <circle cx={BATHINDA_CITY.x} cy={BATHINDA_CITY.y} r="6.5" fill="#f26a1b" />
      <circle cx={BATHINDA_CITY.x} cy={BATHINDA_CITY.y} r="3.2" fill="#0f1d3a" />
    </svg>
  );
}

export function Logo({ className, light = false, compact = false }: { className?: string; light?: boolean; compact?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <BathindaMark className="size-9" />
      {!compact && (
        <div className="leading-none">
          <div className={cn("text-[15px] font-bold tracking-tight", light ? "text-white" : "text-navy-900")}>
            BATHINDA <span className={light ? "text-brand-400" : "text-brand-600"}>360</span>
          </div>
          <div className={cn("mt-0.5 text-[10px] font-medium uppercase tracking-[0.14em]", light ? "text-navy-300" : "text-slate-500")}>Smarter Governance</div>
        </div>
      )}
    </div>
  );
}

/** The Mayor's portrait if an authorised photo has been supplied (public/brand/mayor.jpg), otherwise a monogram. */
export function MayorPortrait({ className, ring = true }: { className?: string; ring?: boolean }) {
  // Tries mayor.jpg, then .png, then .webp in public/brand; falls back to a monogram.
  const sources = [PITCH.photo, PITCH.photo.replace(/\.jpg$/, ".png"), PITCH.photo.replace(/\.jpg$/, ".webp")];
  const [idx, setIdx] = useState(0);
  const failed = idx >= sources.length;
  const initials = PITCH.mayorName.split(" ").filter(Boolean).map((p) => p[0]).filter((_, i, a) => i === 0 || i === a.length - 1).join("");
  return (
    <span className={cn("relative inline-flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-full bg-gradient-to-br from-brand-400 to-brand-700 font-bold text-white", ring && "ring-4 ring-white/15", className)}>
      {!failed ? (
        <img src={sources[idx]} alt={PITCH.mayorName} className="size-full object-cover" onError={() => setIdx((i) => i + 1)} />
      ) : (
        <span aria-label={PITCH.mayorName} className="text-[1.1em] tracking-wide">{initials}</span>
      )}
    </span>
  );
}

export function DemoBanner() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <div role="note" aria-label="Demo data notice" className="no-print sticky top-0 z-[900] border-b border-amber-300 bg-amber-100 text-amber-950 demo-hatch">
      <div className="mx-auto flex max-w-[1600px] items-center gap-2 px-4 py-1.5 text-xs">
        <FlaskConical className="size-3.5 shrink-0" />
        <span className="font-bold tracking-wide">{t("demo.short")}</span>
        <span className="hidden truncate sm:inline">— {t("demo.banner")}</span>
        <button className="ml-auto shrink-0 font-semibold underline underline-offset-2" onClick={() => setOpen(true)}>{t("demo.details")}</button>
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="About this demonstration" description="What is real, what is simulated, and what is proposed.">
          <div className="space-y-3 text-sm text-slate-700">
            <p><strong>Bathinda 360</strong> is an independent, proposed civic-technology initiative. It is <strong>not</strong> an officially approved government platform.</p>
            <ul className="list-disc space-y-1.5 pl-5">
              <li><strong>Working software:</strong> complaint workflow, roles &amp; permissions, AI-assisted triage (rule-based, offline), SLA escalation, analytics, maps, audit trail, in-app notifications, CSV import.</li>
              <li><strong>Fictional data:</strong> every person, complaint, location, vehicle, GPS position, contractor, budget and statistic shown is invented and flagged as demo.</li>
              <li><strong>Demo ward boundaries:</strong> the ward polygons are an illustrative grid, not official Bathinda ward boundaries.</li>
              <li><strong>Not connected:</strong> MC e-Services, mSeva, Digital MC House and BDA systems are mock adapters. No live integration exists until authorised access is granted.</li>
              <li><strong>Not sent:</strong> SMS and email adapters are disabled; the system records them as "not sent". WhatsApp runs in demo mode: messages appear only in the in-app WhatsApp simulator and are never sent to a phone.</li>
            </ul>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function DemoTag({ className }: { className?: string }) {
  return <Badge tone="demo" className={cn("text-[10px] px-1.5 py-0", className)}>DEMO</Badge>;
}

const STATUS_META: Record<Status | "OPEN", { tone: "slate" | "info" | "accent" | "good" | "warning" | "serious" | "critical"; icon: React.ElementType }> = {
  SUBMITTED: { tone: "slate", icon: CircleDashed },
  ASSIGNED: { tone: "info", icon: ArrowRight },
  IN_PROGRESS: { tone: "accent", icon: Loader },
  PENDING_APPROVAL: { tone: "warning", icon: PauseCircle },
  RESOLVED: { tone: "good", icon: CheckCircle2 },
  CLOSED: { tone: "good", icon: CheckCircle2 },
  REJECTED: { tone: "slate", icon: XCircle },
  REOPENED: { tone: "serious", icon: RotateCcw },
  OPEN: { tone: "info", icon: CircleDashed },
};

export function StatusBadge({ status }: { status: Status }) {
  const { t } = useTranslation();
  const m = STATUS_META[status];
  const Icon = m.icon;
  return (
    <Badge tone={m.tone}>
      <Icon className="size-3" aria-hidden />
      {t(`status.${status}`)}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { t } = useTranslation();
  const map = {
    LOW: { tone: "slate", icon: ArrowDown },
    MEDIUM: { tone: "info", icon: ArrowRight },
    HIGH: { tone: "serious", icon: ArrowUp },
    CRITICAL: { tone: "critical", icon: AlertOctagon },
  } as const;
  const m = map[priority];
  const Icon = m.icon;
  return (
    <Badge tone={m.tone}>
      <Icon className="size-3" aria-hidden />
      {t(`priority.${priority}`)}
    </Badge>
  );
}

export function SlaIndicator({ due, overdue, done }: { due: string | null; overdue: boolean; done?: boolean }) {
  if (!due) return <span className="text-slate-400">—</span>;
  if (done) return <span className="text-xs text-slate-500">{fmtDateTime(due)}</span>;
  const soon = !overdue && new Date(due).getTime() - Date.now() < 6 * 3600 * 1000;
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", overdue ? "text-red-700" : soon ? "text-amber-700" : "text-slate-600")} title={fmtDateTime(due)}>
      {overdue ? <AlertTriangle className="size-3.5" /> : <Clock className="size-3.5" />}
      {overdue ? `Overdue ${relTime(due).replace(/^in /, "")}` : `Due ${relTime(due)}`}
    </span>
  );
}

export function ProvenanceBar({ p, period }: { p?: Provenance; period?: string }) {
  if (!p) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
      <span className="inline-flex items-center gap-1.5"><Database className="size-3.5 text-slate-400" />{p.source}</span>
      {p.period_start && (
        <span><span className="text-slate-400">Period:</span> {fmtDateTime(p.period_start)} → {fmtDateTime(p.period_end)}{period ? ` (${period})` : ""}</span>
      )}
      <span><span className="text-slate-400">Data as of:</span> {fmtDateTime(p.latest_record_at)}</span>
      <span><span className="text-slate-400">Generated:</span> {fmtDateTime(p.generated_at)}</span>
      {p.includes_demo_data && <Badge tone="demo" className="text-[10px]">CONTAINS DEMO DATA</Badge>}
      {p.notes.filter((n) => !n.startsWith("Includes")).map((n) => (
        <span key={n} className="inline-flex items-center gap-1 text-slate-500"><Info className="size-3" />{n}</span>
      ))}
    </div>
  );
}

export function Delta({ current, previous, invert = false, suffix = "" }: { current: number | null; previous: number | null; invert?: boolean; suffix?: string }) {
  if (current === null || previous === null || previous === 0) return <span className="text-xs text-slate-400">no prior data</span>;
  const diff = current - previous;
  const pct = (diff / previous) * 100;
  if (Math.abs(pct) < 0.5) return <span className="text-xs text-slate-500">no change</span>;
  const good = invert ? diff < 0 : diff > 0;
  const Icon = diff > 0 ? ArrowUp : ArrowDown;
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-xs font-medium", good ? "text-good-text" : "text-red-700")}>
      <Icon className="size-3" />
      {Math.abs(pct).toFixed(0)}%{suffix} <span className="font-normal text-slate-400">vs prev.</span>
    </span>
  );
}

export function ConfirmButton({ children, onConfirm, title, body, ...p }: React.ComponentProps<typeof Button> & { onConfirm: () => void | Promise<void>; title: string; body: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <>
      <Button {...p} onClick={() => setOpen(true)}>{children}</Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title={title} description={body}>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button loading={busy} onClick={async () => { setBusy(true); try { await onConfirm(); setOpen(false); } finally { setBusy(false); } }}>Confirm</Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
