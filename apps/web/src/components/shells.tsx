import { useState, type ReactNode } from "react";
import { HelpLauncher } from "@/components/ai";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import {
  Bell, BookOpen, Bot, Grid3x3, MessageCircle, MapPinned, Boxes, Building2, ClipboardList, Gauge, Globe, LayoutDashboard, LogOut, Map, Menu, Plus, ScrollText, Settings, Truck, Network, X, FileText, Home, Megaphone, Info, Phone, UserRound, Smartphone, Download,
} from "lucide-react";
import { DemoBanner, Logo, MayorPortrait } from "@/components/domain";
import { UrgentAlertBar } from "@/components/updates";
import { useInstallApp } from "@/lib/pwa";
import { isNative } from "@/lib/native";
import { PITCH } from "@/lib/brand";
import { portalForRole } from "@/lib/portals";
import { Badge, Button } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { setLanguage } from "@/lib/i18n";
import type { Notification } from "@/lib/types";
import { cn, relTime } from "@/lib/utils";

export function LanguageSwitcher({ dark = false }: { dark?: boolean }) {
  const { i18n, t } = useTranslation();
  const langs = [["en", "EN"], ["pa", "ਪੰ"], ["hi", "हि"]] as const;
  return (
    <div className={cn("inline-flex items-center rounded-lg p-0.5", dark ? "bg-white/10" : "bg-slate-100")} role="group" aria-label={t("lang.label")} title={t("lang.review")}>
      <Globe className={cn("mx-1.5 size-3.5", dark ? "text-navy-300" : "text-slate-400")} aria-hidden />
      {langs.map(([code, label]) => (
        <button key={code} onClick={() => setLanguage(code)} aria-pressed={i18n.language === code} lang={code}
          className={cn("rounded-md px-2 py-1 text-xs font-semibold transition", i18n.language === code
            ? dark ? "bg-white text-navy-900" : "bg-white text-navy-900 shadow-sm"
            : dark ? "text-navy-200 hover:text-white" : "text-slate-500 hover:text-navy-800")}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function NotificationBell({ dark = false }: { dark?: boolean }) {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<{ items: Notification[]; unread: number; channels: Record<string, string> }>("/notifications", { query: { page_size: 15, channel: "IN_APP" } }),
    refetchInterval: 30_000,
  });
  const readAll = useMutation({ mutationFn: () => api("/notifications/read-all", { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }) });
  const read = useMutation({ mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }) });
  const unread = data?.unread ?? 0;
  const { user } = useAuth();
  const centerHref = user?.role.code === "CITIZEN" ? "/citizen/notifications" : "/app/notifications";
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button aria-label={`${t("common.notifications")} (${unread} unread)`} className={cn("relative rounded-lg p-2 transition", dark ? "text-navy-200 hover:bg-white/10" : "text-slate-500 hover:bg-slate-100 hover:text-navy-800")}>
          <Bell className="size-[18px]" />
          {unread > 0 && <span className="absolute right-1 top-1 flex min-w-4 items-center justify-center rounded-full bg-critical px-1 text-[10px] font-bold leading-4 text-white">{unread > 99 ? "99+" : unread}</span>}
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={8} className="z-[950] w-[380px] rounded-xl border border-slate-200 bg-white shadow-[var(--shadow-pop)]">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <span className="text-sm font-semibold text-navy-900">{t("common.notifications")}</span>
            <button className="text-xs font-medium text-brand-600 hover:underline disabled:opacity-40" disabled={!unread} onClick={() => readAll.mutate()}>{t("common.markAllRead")}</button>
          </div>
          <div className="max-h-[420px] overflow-y-auto">
            {(data?.items ?? []).length === 0 && <p className="px-4 py-8 text-center text-sm text-slate-500">No notifications yet.</p>}
            {data?.items.map((n) => (
              <DropdownMenu.Item key={n.id} onSelect={() => { if (n.status === "UNREAD") read.mutate(n.id); if (n.link) nav(n.link); }}
                className="flex cursor-pointer gap-3 border-b border-slate-50 px-4 py-3 outline-none data-[highlighted]:bg-slate-50">
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.status === "UNREAD" ? "bg-brand-600" : "bg-transparent")} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-[13px] font-medium text-navy-900">{n.title}</p>
                    {n.channel !== "IN_APP" && <Badge tone={n.status === "SENT" ? "good" : "slate"} className="text-[10px]">{n.channel}: {n.status === "NOT_SENT_ADAPTER_DISABLED" ? "not sent (demo)" : n.status === "SIMULATED_NOT_SENT" ? "simulator only (demo)" : n.status.toLowerCase()}</Badge>}
                  </div>
                  <p className="line-clamp-2 text-xs text-slate-500">{n.body}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">{relTime(n.created_at)}</p>
                </div>
              </DropdownMenu.Item>
            ))}
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-4 py-2.5">
            <span className="text-[11px] text-slate-500">SMS / email: {data?.channels?.SMS === "disabled" ? "not connected" : "configured"} · WhatsApp: {data?.channels?.WHATSAPP === "demo" ? "demo simulator" : data?.channels?.WHATSAPP === "disabled" ? "off" : "on"}</span>
            <DropdownMenu.Item asChild><Link to={centerHref} className="shrink-0 text-xs font-semibold text-brand-700 outline-none hover:underline">Open notification center</Link></DropdownMenu.Item>
          </div>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function UserMenu({ dark = false }: { dark?: boolean }) {
  const { user, logout } = useAuth();
  const { t } = useTranslation();
  const nav = useNavigate();
  if (!user) return null;
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  // Pitch build: the Mayor demo account is presented with the Mayor’s name (see lib/brand.ts).
  const pitchMayor = PITCH.enabled && user.role.code === "MAYOR";
  const shownName = pitchMayor ? PITCH.mayorName : user.full_name;
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button className={cn("flex items-center gap-2.5 rounded-lg py-1 pl-1 pr-2 text-left transition", dark ? "hover:bg-white/10" : "hover:bg-slate-100")} aria-label="Account menu">
          {pitchMayor ? <MayorPortrait className="size-8 text-[11px]" ring={false} /> : <span className="flex size-8 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-700 text-xs font-bold text-white">{initials}</span>}
          <span className="hidden leading-tight md:block">
            <span className={cn("block max-w-44 truncate text-[13px] font-medium", dark ? "text-white" : "text-navy-900")}>{shownName}</span>
            <span className={cn("block text-[11px]", dark ? "text-navy-300" : "text-slate-500")}>{user.role.name}{user.department ? ` · ${user.department.code}` : ""}</span>
          </span>
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={8} className="z-[950] min-w-56 rounded-xl border border-slate-200 bg-white p-1 shadow-[var(--shadow-pop)]">
          <div className="px-3 py-2">
            <p className="text-sm font-medium text-navy-900">{user.full_name}</p>
            <p className="text-xs text-slate-500">{user.email}</p>
            {user.is_demo && <Badge tone="demo" className="mt-1.5 text-[10px]">DEMO ACCOUNT</Badge>}
          </div>
          <DropdownMenu.Separator className="my-1 h-px bg-slate-100" />
          <DropdownMenu.Item onSelect={async () => { const back = portalForRole(user.role.code)?.key; await logout(); nav(back ? `/login/${back}` : "/login"); }} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm text-navy-800 outline-none data-[highlighted]:bg-slate-100">
            <LogOut className="size-4" /> {t("common.signOut")}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

type NavItem = { to: string; label: string; icon: React.ElementType; perm?: string | string[]; end?: boolean; hide?: boolean };

export function StaffShell() {
  const { t } = useTranslation();
  const { can, user } = useAuth();
  const [mobile, setMobile] = useState(false);
  const isCouncillor = user?.role.code === "COUNCILLOR";
  const homeLabel = ({ MAYOR: t("nav.mayorOffice"), DEPARTMENT_HEAD: t("nav.deptDesk"), FIELD_OFFICER: t("nav.myDay"), AUDITOR: t("nav.assurance"), SUPER_ADMIN: t("nav.console") } as Record<string, string>)[user?.role.code ?? ""] ?? t("nav.commandCentre");
  const groups: { label: string; items: NavItem[] }[] = [
    {
      label: t("nav.operations"),
      items: [
        { to: "/app", label: homeLabel, icon: LayoutDashboard, end: true, hide: isCouncillor },
        ...(isCouncillor && user?.ward ? [{ to: `/app/wards/${user.ward.id}`, label: t("nav.myWard"), icon: MapPinned }] : []),
        { to: "/app/wards", label: t("nav.wardPerformance"), icon: Grid3x3, perm: "complaint:read_all", end: true },
        { to: "/app/complaints", label: isCouncillor ? t("nav.wardComplaints") : t("nav.complaints"), icon: ClipboardList, perm: ["complaint:read_all", "complaint:read_department", "complaint:read_assigned", "complaint:read_ward"] },
        { to: "/app/map", label: t("nav.map"), icon: Map, perm: "gis:read" },
        { to: "/app/sanitation", label: t("nav.sanitation"), icon: Truck, perm: "sanitation:read" },
        { to: "/app/infrastructure", label: t("nav.infrastructure"), icon: Building2, perm: "infrastructure:read" },
        { to: "/app/projects", label: t("nav.projects"), icon: Boxes, perm: "projects:read" },
      ],
    },
    {
      label: t("nav.communication"),
      items: [
        { to: "/app/notifications", label: t("nav.notifications"), icon: Bell },
        { to: "/app/announcements", label: t("nav.cityUpdates"), icon: Megaphone, perm: "announcements:publish" },
        { to: "/app/whatsapp", label: "WhatsApp", icon: MessageCircle, perm: "whatsapp:manage" },
      ],
    },
    { label: t("nav.intelligence"), items: [{ to: "/app/assistant", label: t("nav.assistant"), icon: Bot, perm: "ai:assistant" }, { to: "/app/knowledge", label: t("nav.knowledge"), icon: BookOpen, perm: "knowledge:manage" }, { to: "/app/reports", label: t("nav.reports"), icon: FileText, perm: "analytics:read", hide: isCouncillor }] },
    {
      label: t("nav.platform"),
      items: [
        { to: "/app/integrations", label: t("nav.integrations"), icon: Network, perm: "integrations:read" },
        { to: "/app/admin", label: t("nav.admin"), icon: Settings, perm: ["users:manage", "departments:manage", "sla:manage", "settings:manage"] },
        { to: "/app/audit", label: t("nav.audit"), icon: ScrollText, perm: "audit:read" },
      ],
    },
  ];
  const allowed = (i: NavItem) => !i.hide && (!i.perm || (Array.isArray(i.perm) ? i.perm.some(can) : can(i.perm)));

  const sidebar = (
    <nav className="flex h-full flex-col bg-navy-950 text-navy-100">
      <div className="flex h-16 items-center px-5">
        <Link to="/app" onClick={() => setMobile(false)}><Logo light /></Link>
      </div>
      <div className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {groups.map((g) => {
          const items = g.items.filter(allowed);
          if (!items.length) return null;
          return (
            <div key={g.label}>
              <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-navy-400">{g.label}</p>
              <ul className="space-y-0.5">
                {items.map((i) => (
                  <li key={i.to}>
                    <NavLink to={i.to} end={i.end} onClick={() => setMobile(false)}
                      className={({ isActive }) => cn("flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition",
                        isActive ? "bg-brand-600 text-white shadow-[0_6px_16px_-8px_rgb(201_74_12)]" : "text-navy-200 hover:bg-white/5 hover:text-white")}>
                      <i.icon className="size-[18px]" />
                      {i.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
      <div className="border-t border-white/10 p-4 text-[11px] leading-relaxed text-navy-400">
        <p className="font-medium text-navy-200">{user?.role.name}</p>
        <p>{t("brand.proposal")}</p>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen">
      <DemoBanner />
      <div className="flex">
        <aside className="no-print sticky top-[29px] hidden h-[calc(100vh-29px)] w-64 shrink-0 lg:block">{sidebar}</aside>
        {mobile && (
          <div className="fixed inset-0 z-[960] lg:hidden">
            <div className="absolute inset-0 bg-navy-950/50" onClick={() => setMobile(false)} />
            <aside className="absolute inset-y-0 left-0 w-72">{sidebar}</aside>
            <button className="absolute right-4 top-4 rounded-lg bg-white p-2" onClick={() => setMobile(false)} aria-label="Close menu"><X className="size-5" /></button>
          </div>
        )}
        <div className="min-w-0 flex-1">
          <header className="no-print sticky top-[29px] z-[800] flex h-16 items-center gap-3 border-b border-slate-200 bg-white/85 px-4 backdrop-blur md:px-8">
            <button className="rounded-lg p-2 text-navy-700 hover:bg-slate-100 lg:hidden" onClick={() => setMobile(true)} aria-label="Open menu"><Menu className="size-5" /></button>
            <div className="hidden items-center gap-2 text-sm text-slate-500 md:flex">
              <Gauge className="size-4 text-brand-600" />
              <span>Municipal Corporation Bathinda — <span className="font-medium text-navy-800">operations workspace (prototype)</span></span>
            </div>
            <div className="ml-auto flex items-center gap-2">
              <LanguageSwitcher />
              <NotificationBell />
              <UserMenu />
            </div>
          </header>
          <main className="mx-auto max-w-[1440px] px-4 py-6 md:px-8 md:py-8">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}

/** Bottom tab bar on phones (and in the installed app). Report is the raised centre action. */
function MobileTabBar() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isCitizen = user?.role.code === "CITIZEN";
  const unread = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<{ items: Notification[]; unread: number; channels: Record<string, string> }>("/notifications", { query: { page_size: 15, channel: "IN_APP" } }),
    enabled: isCitizen, refetchInterval: 30_000,
  }).data?.unread ?? 0;
  const tabs: { to: string; label: string; icon: React.ElementType; badge?: number; end?: boolean }[] = [
    { to: "/", label: t("nav.home"), icon: Home, end: true },
    { to: "/info", label: t("mobile.updates"), icon: Megaphone },
    isCitizen
      ? { to: "/citizen/notifications", label: t("mobile.alerts"), icon: Bell, badge: unread }
      : { to: "/info?tab=helplines", label: t("mobile.helplines"), icon: Phone },
    user ? { to: isCitizen ? "/citizen" : "/app", label: isCitizen ? t("mobile.me") : "Workspace", icon: isCitizen ? UserRound : LayoutDashboard, end: true }
         : { to: "/login/citizen", label: t("common.signIn"), icon: UserRound },
  ];
  const item = (x: (typeof tabs)[number]) => (
    <NavLink key={x.to} to={x.to} end={x.end}
      className={({ isActive }) => cn("relative flex flex-1 flex-col items-center gap-0.5 pt-2 pb-1 text-[11px] font-medium", isActive ? "text-brand-700" : "text-slate-500")}>
      <x.icon className="size-[22px]" />
      <span className="max-w-full truncate px-1">{x.label}</span>
      {!!x.badge && <span className="absolute left-1/2 top-1 ml-1.5 min-w-4 rounded-full bg-critical px-1 text-center text-[10px] font-bold leading-4 text-white">{x.badge > 99 ? "99+" : x.badge}</span>}
    </NavLink>
  );
  return (
    <nav aria-label="App navigation" className="no-print fixed inset-x-0 bottom-0 z-[850] border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
      <div className="mx-auto flex max-w-lg items-end">
        {item(tabs[0])}{item(tabs[1])}
        <Link to={isCitizen || !user ? "/citizen/report" : "/app/complaints"} className="flex flex-1 flex-col items-center pb-1" aria-label={t("nav.newComplaint")}>
          <span className="-mt-5 flex size-14 items-center justify-center rounded-full bg-brand-600 text-white shadow-lg shadow-brand-600/30 ring-4 ring-white"><Plus className="size-7" /></span>
          <span className="mt-0.5 text-[11px] font-semibold text-brand-700">{t("mobile.report")}</span>
        </Link>
        {item(tabs[2])}{item(tabs[3])}
      </div>
    </nav>
  );
}

/** Slide-over menu for phones: every public page, language, install, sign-in. */
function MobileMenu({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const app = useInstallApp();
  if (!open) return null;
  const links: [string, string, React.ElementType][] = [
    ["/", t("nav.home"), Home], ["/info", t("nav.infoCenter"), Info], ["/transparency", t("nav.transparency"), FileText],
    ["/services", t("nav.services"), Globe],
    ...(isNative() ? [["/server-settings", "Server settings", Settings] as [string, string, React.ElementType]] : [["/get-app", t("mobile.getApp"), Smartphone] as [string, string, React.ElementType]]),
  ];
  return (
    <div className="fixed inset-0 z-[960] lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
      <div className="absolute inset-0 bg-navy-950/50" onClick={onClose} />
      <div className="absolute inset-y-0 right-0 flex w-[82%] max-w-xs flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <Logo />
          <button onClick={onClose} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Close menu"><X className="size-5" /></button>
        </div>
        <nav className="flex-1 overflow-y-auto p-2">
          {links.map(([to, label, Icon]) => (
            <NavLink key={to} to={to} end onClick={onClose} className={({ isActive }) => cn("flex items-center gap-3 rounded-lg px-3 py-3 text-[15px] font-medium", isActive ? "bg-brand-50 text-brand-700" : "text-navy-900 hover:bg-slate-50")}>
              <Icon className="size-5" />{label}
            </NavLink>
          ))}
          <div className="mt-3 border-t border-slate-100 px-3 pt-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{t("lang.label")}</p>
            <LanguageSwitcher />
          </div>
          {!app.installed && (app.canPrompt ? (
            <Button className="mx-3 mt-5 w-[calc(100%-1.5rem)]" onClick={() => { void app.install(); onClose(); }}><Download />{t("mobile.install")}</Button>
          ) : (
            <Button asChild variant="outline" className="mx-3 mt-5 w-[calc(100%-1.5rem)]"><Link to="/get-app" onClick={onClose}><Smartphone />{t("mobile.install")}</Link></Button>
          ))}
        </nav>
        <div className="border-t border-slate-100 p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          {user ? (
            <Button variant="outline" className="w-full" onClick={() => { onClose(); void logout(); }}><LogOut />{t("common.signOut")}</Button>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Button asChild variant="outline"><Link to="/login" onClick={onClose}>{t("common.signIn")}</Link></Button>
              <Button asChild><Link to="/register" onClick={onClose}>{t("common.register")}</Link></Button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function PublicShell({ children }: { children?: ReactNode }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isCitizen = user?.role.code === "CITIZEN";
  const [menu, setMenu] = useState(false);
  return (
    <div className="flex min-h-screen flex-col">
      <DemoBanner />
      <header className="sticky top-[29px] z-[800] border-b border-white/10 bg-navy-950/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4 md:px-6 lg:h-16 lg:gap-6">
          <Link to="/" className="shrink-0"><Logo light /></Link>
          <nav className="hidden items-center gap-0.5 text-sm lg:flex">
            {[
              ["/", t("nav.home"), Home],
              ["/transparency", t("nav.transparency"), FileText],
              ["/info", t("nav.infoCenter"), Info],
              ["/services", t("nav.services"), Globe],
              ...(isCitizen ? [["/citizen", t("nav.citizenHome"), LayoutDashboard] as const] : []),
            ].map(([to, label]) => (
              <NavLink key={to as string} to={to as string} end className={({ isActive }) => cn("whitespace-nowrap rounded-lg px-2.5 py-2 font-medium transition", isActive ? "bg-white/10 text-white" : "text-navy-200 hover:text-white")}>
                {label as string}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <span className="hidden sm:block"><LanguageSwitcher dark /></span>
            {user ? (
              <>
                {isCitizen && <Button asChild size="sm" className="hidden lg:inline-flex"><Link to="/citizen/report"><Plus /> {t("nav.newComplaint")}</Link></Button>}
                {!isCitizen && <Button asChild size="sm" variant="subtle" className="hidden sm:inline-flex"><Link to="/app">Workspace</Link></Button>}
                <NotificationBell dark />
                <span className="hidden lg:block"><UserMenu dark /></span>
              </>
            ) : (
              <>
                <Button asChild size="sm" variant="ghost" className="hidden text-white hover:bg-white/10 sm:inline-flex"><Link to="/login">{t("common.signIn")}</Link></Button>
                <Button asChild size="sm" className="hidden sm:inline-flex"><Link to="/register">{t("common.register")}</Link></Button>
              </>
            )}
            <button className="rounded-lg p-2 text-navy-100 hover:bg-white/10 lg:hidden" onClick={() => setMenu(true)} aria-label="Open menu"><Menu className="size-6" /></button>
          </div>
        </div>
      </header>
      <UrgentAlertBar />
      <main className="flex-1 pb-[calc(5rem+env(safe-area-inset-bottom))] lg:pb-0">{children ?? <Outlet />}</main>
      <HelpLauncher />
      <footer className="hidden border-t border-slate-200 bg-white lg:block">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-8 text-xs text-slate-500 md:flex-row md:items-center md:justify-between md:px-6">
          <div className="flex items-center gap-3"><Logo compact /><span>{t("brand.proposal")}</span></div>
          <div className="flex gap-4">
            <Link to="/info" className="hover:text-navy-800">{t("nav.infoCenter")}</Link>
            <Link to="/get-app" className="hover:text-navy-800">{t("mobile.getApp")}</Link>
            <Link to="/privacy" className="hover:text-navy-800">Privacy notice</Link>
            <Link to="/services" className="hover:text-navy-800">{t("nav.services")}</Link>
            <a href="/api/v1/docs" className="hover:text-navy-800">API docs</a>
          </div>
        </div>
      </footer>
      <MobileTabBar />
      <MobileMenu open={menu} onClose={() => setMenu(false)} />
    </div>
  );
}
