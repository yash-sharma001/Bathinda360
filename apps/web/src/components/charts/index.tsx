import { useState, type ReactNode } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarChart3, Table2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Table, Td, Th } from "@/components/ui";
import { cn, fmtNumber } from "@/lib/utils";

/* Validated with dataviz/scripts/validate_palette.js (light surface): all hard checks pass.
   Contrast WARN on series-2/3 → every chart ships visible legend + table view. */
/** Validated categorical order (dataviz validator, light surface): saffron, civic blue, teal. */
export const SERIES = ["#e0590b", "#2456d6", "#0b9cb8"] as const;
const GRID = "#e8ecf3";
const AXIS = "#64748b";

export type Column<T> = { key: keyof T & string; label: string; align?: "right"; render?: (row: T) => ReactNode };

export function ChartCard<T>({ title, description, actions, rows, columns, children, height = 260, className }: {
  title: string; description?: ReactNode; actions?: ReactNode; rows: T[]; columns: Column<T>[]; children: ReactNode; height?: number; className?: string;
}) {
  const [mode, setMode] = useState<"chart" | "table">("chart");
  return (
    <Card className={className}>
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          {description && <CardDescription className="mt-0.5">{description}</CardDescription>}
        </div>
        <div className="flex items-center gap-2">
          {actions}
          <div className="inline-flex rounded-lg bg-slate-100 p-0.5" role="group" aria-label="View as">
            <button aria-pressed={mode === "chart"} onClick={() => setMode("chart")} className={cn("rounded-md p-1.5", mode === "chart" ? "bg-white text-navy-900 shadow-sm" : "text-slate-500")} title="Chart"><BarChart3 className="size-3.5" /></button>
            <button aria-pressed={mode === "table"} onClick={() => setMode("table")} className={cn("rounded-md p-1.5", mode === "table" ? "bg-white text-navy-900 shadow-sm" : "text-slate-500")} title="Table"><Table2 className="size-3.5" /></button>
          </div>
        </div>
      </CardHeader>
      <CardContent className={mode === "table" ? "px-0" : undefined}>
        {mode === "chart" ? (
          <div style={{ height }}>{children}</div>
        ) : (
          <div className="overflow-y-auto" style={{ maxHeight: height + 20 }}>
            <Table>
              <thead><tr>{columns.map((c) => <Th key={c.key} className={c.align === "right" ? "text-right" : undefined}>{c.label}</Th>)}</tr></thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i}>{columns.map((c) => <Td key={c.key} className={cn("tnum", c.align === "right" && "text-right")}>{c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}</Td>)}</tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}

function TooltipBox({ active, payload, label, labelFormatter }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string; labelFormatter?: (l: string) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-[var(--shadow-pop)]">
      <p className="mb-1 font-medium text-navy-900">{labelFormatter ? labelFormatter(String(label)) : label}</p>
      {payload.map((p) => (
        <p key={p.name} className="flex items-center gap-2 text-slate-600">
          <span className="inline-block size-2 rounded-sm" style={{ background: p.color }} />
          <span>{p.name}</span>
          <span className="tnum ml-auto pl-4 font-semibold text-navy-900">{fmtNumber(p.value)}</span>
        </p>
      ))}
    </div>
  );
}

export function TrendChart({ data, series, xFormatter }: { data: Record<string, unknown>[]; series: { key: string; label: string; color: string }[]; xFormatter?: (v: string) => string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`g-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.16} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="bucket" tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 11 }} tickFormatter={xFormatter} minTickGap={24} />
        <YAxis tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 11 }} allowDecimals={false} width={44} />
        <Tooltip content={<TooltipBox labelFormatter={xFormatter} />} cursor={{ stroke: "#94a3b8", strokeDasharray: "3 3" }} />
        {series.map((s) => (
          <Area key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} fill={`url(#g-${s.key})`} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function GroupedBars({ data, categoryKey, series, layout = "vertical", onSelect, stacked = false }: {
  data: Record<string, unknown>[]; categoryKey: string; series: { key: string; label: string; color: string }[]; layout?: "vertical" | "horizontal"; onSelect?: (row: Record<string, unknown>) => void; stacked?: boolean;
}) {
  const horizontal = layout === "horizontal";
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} margin={{ top: 8, right: 12, left: horizontal ? 8 : -12, bottom: 0 }} barGap={2} barCategoryGap={horizontal ? "28%" : "22%"}>
        <CartesianGrid stroke={GRID} vertical={horizontal} horizontal={!horizontal} />
        {horizontal ? (
          <>
            <XAxis type="number" tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 11 }} allowDecimals={false} />
            <YAxis type="category" dataKey={categoryKey} tickLine={false} axisLine={false} tick={{ fill: "#334155", fontSize: 12 }} width={150} />
          </>
        ) : (
          <>
            <XAxis dataKey={categoryKey} tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 11 }} interval={data.length > 14 ? "preserveStartEnd" : 0} minTickGap={12} />
            <YAxis tickLine={false} axisLine={false} tick={{ fill: AXIS, fontSize: 11 }} allowDecimals={false} width={44} />
          </>
        )}
        <Tooltip content={<TooltipBox />} cursor={{ fill: "rgb(36 86 214 / 0.05)" }} />
        {series.map((s, si) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} stackId={stacked ? "stack" : undefined}
            stroke={stacked ? "#fff" : undefined} strokeWidth={stacked ? 1 : 0}
            radius={stacked && si < series.length - 1 ? 0 : horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} maxBarSize={horizontal ? 14 : stacked ? 18 : 22}
            onClick={onSelect ? (d) => onSelect(d.payload as Record<string, unknown>) : undefined} cursor={onSelect ? "pointer" : undefined}>
            {data.map((_, i) => <Cell key={i} />)}
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Stat tile — a hero number when a chart would be overkill. */
export function StatTile({ label, value, sub, icon: Icon, tone = "info", hint }: { label: string; value: ReactNode; sub?: ReactNode; icon?: React.ElementType; tone?: "info" | "accent" | "critical" | "warning" | "good" | "slate"; hint?: string }) {
  const tones = {
    info: "bg-brand-50 text-brand-600",
    accent: "bg-accent-50 text-accent-600",
    critical: "bg-red-50 text-red-600",
    warning: "bg-amber-50 text-amber-700",
    good: "bg-emerald-50 text-good-text",
    slate: "bg-slate-100 text-slate-600",
  };
  return (
    <Card className="p-4" title={hint}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-[13px] font-medium text-slate-500">{label}</p>
        {Icon && <span className={cn("hidden size-8 shrink-0 items-center justify-center rounded-lg sm:flex", tones[tone])}><Icon className="size-4" /></span>}
      </div>
      <p className="tnum mt-1 text-[28px] font-semibold leading-tight tracking-tight text-navy-900">{value}</p>
      {sub && <div className="mt-1">{sub}</div>}
    </Card>
  );
}
