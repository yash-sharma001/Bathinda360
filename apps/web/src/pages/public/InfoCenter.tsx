import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Ambulance, Archive, BellRing, Building, ExternalLink, Flame, Info, Landmark, MapPinned, Megaphone, Phone, Plug, Shield, ShieldAlert, Siren,
  MessageCircleQuestion, Smartphone, UserRound, Users,
} from "lucide-react";
import { HelpChat, useAiStatus } from "@/components/ai";
import { BathindaMark } from "@/components/domain";
import { Badge, Button, Callout, Card, EmptyState, ErrorState, Select, Skeleton } from "@/components/ui";
import { CATEGORY_ICON, UpdateCard } from "@/components/updates";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CityUpdatePage, Ward } from "@/lib/types";
import { cn } from "@/lib/utils";

type Tab = "updates" | "ask" | "helplines" | "services" | "city";

/** National / state helpline numbers that apply in Bathinda. Shown with a "verify locally" note. */
const HELPLINES: { n: string; label: string; sub: string; icon: React.ElementType; urgent?: boolean }[] = [
  { n: "112", label: "Emergency (all services)", sub: "Police, fire and ambulance: India's single emergency number", icon: Siren, urgent: true },
  { n: "100", label: "Police", sub: "Punjab Police", icon: Shield, urgent: true },
  { n: "101", label: "Fire", sub: "Fire & emergency services", icon: Flame, urgent: true },
  { n: "108", label: "Ambulance", sub: "Emergency medical transport", icon: Ambulance, urgent: true },
  { n: "1077", label: "District disaster control room", sub: "Floods, heavy rain and other disasters", icon: ShieldAlert },
  { n: "181", label: "Women helpline", sub: "Support for women in distress", icon: UserRound },
  { n: "1098", label: "Childline", sub: "Children in need of care or protection", icon: Users },
  { n: "1930", label: "Cyber crime", sub: "Online fraud: call immediately, or report at cybercrime.gov.in", icon: Smartphone },
  { n: "1912", label: "Electricity complaints", sub: "PSPCL power supply faults (not streetlights)", icon: Plug },
];

const TABS: { key: Tab; label: string; icon: React.ElementType }[] = [
  { key: "updates", label: "City updates", icon: Megaphone },
  { key: "ask", label: "Ask a question", icon: MessageCircleQuestion },
  { key: "helplines", label: "Helplines", icon: Phone },
  { key: "services", label: "Official services", icon: Landmark },
  { key: "city", label: "About the city", icon: MapPinned },
];

function Updates() {
  const { user } = useAuth();
  const [sp, setSp] = useSearchParams();
  const ward = sp.get("ward") ?? "";
  const cat = sp.get("category") ?? "";
  const archive = sp.get("archive") === "1";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }); };
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards"), staleTime: 3_600_000 });
  const q = useQuery({
    queryKey: ["public", "updates", ward, cat, archive],
    queryFn: () => api<CityUpdatePage>("/public/announcements", { query: { ward_id: ward || undefined, category: cat ? [cat] : undefined, archive, page_size: 50 } }),
    refetchInterval: 60_000,
  });
  const cats = q.data?.categories ?? [];

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <div className="min-w-0">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Select value={ward} onChange={(e) => set("ward", e.target.value)} className="w-56" aria-label="Ward">
            <option value="">All wards (city-wide view)</option>
            {wards.data?.map((w) => <option key={w.id} value={w.id}>Ward {String(w.number).padStart(2, "0")} · {w.name}</option>)}
          </Select>
          <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" className="size-4 accent-brand-600" checked={archive} onChange={(e) => set("archive", e.target.checked ? "1" : "")} />
            <Archive className="size-4" />Include expired
          </label>
        </div>
        <div className="mb-5 flex flex-wrap gap-1.5" role="group" aria-label="Topic">
          {[{ code: "", label: "All topics" }, ...cats].map((c) => {
            const Icon = c.code ? CATEGORY_ICON[c.code] : Megaphone;
            const on = cat === c.code;
            return (
              <button key={c.code || "all"} onClick={() => set("category", c.code)} aria-pressed={on}
                className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition",
                  on ? "border-brand-600 bg-brand-600 text-white" : "border-slate-200 bg-white text-slate-600 hover:border-brand-300 hover:text-navy-900")}>
                {Icon && <Icon className="size-3.5" />}{c.label}
              </button>
            );
          })}
        </div>
        {q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !q.data ? (
          <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28" />)}</div>
        ) : q.data.items.length === 0 ? (
          <EmptyState icon={Megaphone} title="No updates match" body={ward ? "There are no current updates for this ward or for the whole city." : "Try another topic, or include expired updates."} />
        ) : (
          <div className="space-y-3" data-testid="update-feed">
            {q.data.items.map((u) => <UpdateCard key={u.id} u={u} compact to={`/info/updates/${u.id}`} />)}
          </div>
        )}
      </div>
      <aside className="space-y-4">
        <Card className="p-5">
          <div className="flex items-center gap-2 font-semibold text-navy-900"><BellRing className="size-5 text-brand-600" />Get updates for your ward</div>
          <p className="mt-2 text-sm text-slate-600">
            Signed-in residents automatically receive updates for their ward and the whole city in their Notification Center, and can choose the topics they follow.
          </p>
          {user?.role.code === "CITIZEN" ? (
            <Button asChild className="mt-4 w-full" variant="outline"><Link to="/citizen/notifications">Open my notifications</Link></Button>
          ) : !user ? (
            <Button asChild className="mt-4 w-full"><Link to="/login/citizen">Sign in with mobile OTP</Link></Button>
          ) : null}
        </Card>
        <Card className="p-5 text-sm text-slate-600">
          <p className="font-semibold text-navy-900">Who publishes here?</p>
          <p className="mt-2">Only authorised offices: the Mayor's Office, the Municipal Commissioner, department heads (for their department) and ward councillors (for their own ward). Every update shows who issued it.</p>
          <p className="mt-2">Updates are never edited after publishing. A wrong update is withdrawn, and the withdrawal stays visible.</p>
        </Card>
      </aside>
    </div>
  );
}

function Helplines() {
  return (
    <div>
      <Callout tone="warning" icon={Siren} className="mb-5" title="In an emergency, call 112">
        Bathinda 360 is not an emergency service. Do not use complaints or updates to report emergencies.
      </Callout>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {HELPLINES.map((h) => (
          <a key={h.n} href={`tel:${h.n}`} className="group">
            <Card className={cn("flex h-full items-center gap-4 p-4 transition group-hover:border-brand-300 group-hover:shadow-md", h.urgent && "border-red-200")}>
              <span className={cn("flex size-11 shrink-0 items-center justify-center rounded-xl", h.urgent ? "bg-red-50 text-red-700" : "bg-brand-50 text-brand-700")}><h.icon className="size-5" /></span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-navy-900">{h.label}</p>
                <p className="text-xs text-slate-500">{h.sub}</p>
              </div>
              <span className="tnum text-xl font-bold text-navy-900 group-hover:text-brand-700">{h.n}</span>
            </Card>
          </a>
        ))}
      </div>
      <Card className="mt-5 flex flex-wrap items-center gap-4 p-5">
        <span className="flex size-11 items-center justify-center rounded-xl bg-navy-900 text-white"><Building className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-navy-900">Municipal Corporation Bathinda: civic complaints helpline</p>
          <p className="text-sm text-slate-600">The Corporation publishes its toll-free complaint helpline and office contacts on its official website.</p>
        </div>
        <Button asChild variant="outline"><a href="https://mcbathinda.com/" target="_blank" rel="noopener noreferrer">mcbathinda.com <ExternalLink /></a></Button>
      </Card>
      <p className="mt-4 text-xs text-slate-500">National and Punjab helpline numbers, listed for convenience. Numbers can change, so confirm with the official source. Tap a number to call on a phone.</p>
    </div>
  );
}

function Services() {
  const links = useQuery({ queryKey: ["public", "links"], queryFn: () => api<{ items: { label: string; url: string; authority: string }[] }>("/public/service-links") });
  return (
    <div>
      <Callout icon={Info} className="mb-5" title="Use the official service for these transactions">
        Property tax, water bills, certificates, building plans and BDA matters are handled by the existing official portals. Bathinda 360 links to them and does not copy them.
      </Callout>
      <div className="grid gap-3 sm:grid-cols-2">
        {links.data?.items.map((l) => (
          <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer" className="group">
            <Card className="flex h-full items-start justify-between gap-3 p-5 transition group-hover:border-brand-300 group-hover:shadow-md">
              <div><p className="font-semibold text-navy-900">{l.label}</p><p className="mt-1 text-sm text-slate-500">{l.authority}</p></div>
              <ExternalLink className="size-4 shrink-0 text-slate-400 group-hover:text-brand-600" />
            </Card>
          </a>
        ))}
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <Link to="/transparency" className="group"><Card className="h-full p-5 transition group-hover:border-brand-300"><p className="font-semibold text-navy-900">City performance (transparency portal)</p><p className="mt-1 text-sm text-slate-500">How quickly complaints are resolved, by ward and department.</p></Card></Link>
        <Link to="/citizen/report" className="group"><Card className="h-full p-5 transition group-hover:border-brand-300"><p className="font-semibold text-navy-900">Report a civic problem</p><p className="mt-1 text-sm text-slate-500">Garbage, potholes, streetlights, water, sewerage: track it until it is fixed.</p></Card></Link>
      </div>
    </div>
  );
}

function City() {
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards"), staleTime: 3_600_000 });
  const demoWards = useMemo(() => (wards.data ?? []).every((w) => w.boundary_source === "DEMO"), [wards.data]);
  return (
    <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
      <Card className="p-6">
        <div className="flex items-center gap-3"><BathindaMark className="size-11" /><div><p className="text-lg font-semibold text-navy-900">Bathinda</p><p className="text-sm text-slate-500">Malwa region, Punjab</p></div></div>
        <div className="mt-4 space-y-3 text-sm leading-relaxed text-slate-700">
          <p>Bathinda is one of Punjab's major cities and the headquarters of Bathinda district in the Malwa region. Civic services in the city are provided by the <b>Municipal Corporation Bathinda</b>, led by the elected Mayor and the Municipal Commissioner.</p>
          <p>The city is divided into <b>50 wards</b>, each represented by an elected councillor. Colonies developed by the <b>Bathinda Development Authority (BDA)</b> fall under a separate authority for some services.</p>
          <p>For official figures, notifications and orders, always refer to the Corporation's official website.</p>
        </div>
      </Card>
      <Card className="p-6">
        <div className="flex items-center justify-between"><p className="font-semibold text-navy-900">Wards</p>{demoWards && <Badge tone="demo">DEMO boundaries</Badge>}</div>
        <p className="mt-1 text-sm text-slate-500">Choose your ward to see the updates that apply to you.</p>
        <div className="mt-4 grid max-h-72 grid-cols-5 gap-1.5 overflow-y-auto sm:grid-cols-8 lg:grid-cols-5">
          {wards.data?.map((w) => (
            <Link key={w.id} to={`/info?ward=${w.id}`} title={w.name} className="rounded-lg border border-slate-200 py-2 text-center text-sm font-semibold text-navy-800 hover:border-brand-400 hover:bg-brand-50">
              {String(w.number).padStart(2, "0")}
            </Link>
          ))}
        </div>
        {demoWards && <p className="mt-3 text-xs text-slate-500">Ward names and map shapes in this demo are placeholders, not official boundaries.</p>}
      </Card>
    </div>
  );
}

function AskTab() {
  const s = useAiStatus().data;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <Card className="p-5"><HelpChat /></Card>
      <aside className="space-y-4">
        <Card className="space-y-2 p-5 text-sm text-slate-700">
          <p className="font-semibold text-navy-900">How answers are made</p>
          <ol className="list-decimal space-y-1 pl-4 text-xs text-slate-600">
            <li>Your question is matched against documents that officials have approved: official service links, how the platform works, complaint deadlines, departments and city updates.</li>
            <li>{s?.generation.enabled ? "An AI model reads only those passages and writes a short answer, citing each source." : "The most relevant sentences are quoted from those passages (no AI model is connected right now)."}</li>
            <li>Every answer lists its sources so you can check them. If the documents don’t cover your question, the assistant says so.</li>
          </ol>
        </Card>
        <Callout tone="slate" icon={Info}>For official transactions (tax, bills, certificates) use the official portals. In an emergency call <b>112</b>.</Callout>
      </aside>
    </div>
  );
}

export default function InfoCenter() {
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get("tab") as Tab) || "updates";
  const q = useQuery({ queryKey: ["public", "updates", "count"], queryFn: () => api<CityUpdatePage>("/public/announcements", { query: { page_size: 1 } }) });
  return (
    <div>
      <section className="bg-gradient-to-br from-brand-500 via-brand-600 to-brand-800 text-white">
        <div className="mx-auto max-w-7xl px-4 pb-6 pt-10 md:px-6">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-100">Bathinda 360</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight md:text-4xl">Bathinda Info Center</h1>
          <p className="mt-2 max-w-2xl text-brand-50">Official city and ward updates, emergency helplines and links to municipal services, in one place.</p>
          <div className="mt-5 flex flex-wrap gap-2 text-sm">
            <span className="rounded-full bg-white/15 px-3 py-1">{q.data ? `${q.data.total} current update${q.data.total === 1 ? "" : "s"}` : "…"}</span>
            {!!q.data?.urgent_citywide.length && <span className="rounded-full bg-critical px-3 py-1 font-semibold">{q.data.urgent_citywide.length} urgent alert</span>}
            <a href="tel:112" className="rounded-full bg-white px-3 py-1 font-semibold text-red-700">Emergency: 112</a>
          </div>
        </div>
        <div className="mx-auto max-w-7xl px-4 md:px-6">
          <div className="flex gap-1 overflow-x-auto" role="tablist">
            {TABS.map((t) => (
              <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setSp(t.key === "updates" ? {} : { tab: t.key }, { replace: true })}
                className={cn("inline-flex shrink-0 items-center gap-2 rounded-t-xl px-4 py-2.5 text-sm font-medium transition",
                  tab === t.key ? "bg-slate-50 text-navy-900" : "text-brand-50 hover:bg-white/10")}>
                <t.icon className="size-4" />{t.label}
              </button>
            ))}
          </div>
        </div>
      </section>
      <div className="mx-auto max-w-7xl px-4 py-8 md:px-6">
        {tab === "updates" && <Updates />}
        {tab === "ask" && <AskTab />}
        {tab === "helplines" && <Helplines />}
        {tab === "services" && <Services />}
        {tab === "city" && <City />}
      </div>
    </div>
  );
}
