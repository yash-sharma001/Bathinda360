import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { BathindaMark, MayorPortrait } from "@/components/domain";
import { PITCH } from "@/lib/brand";
import { PORTALS } from "@/lib/portals";
import { cn } from "@/lib/utils";

/** Sign-in hub: every role has its own sign-in page. */
export default function Login() {
  const [citizen, ...staff] = PORTALS;
  return (
    <div className="mx-auto max-w-6xl px-4 py-12 md:px-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="flex items-center gap-4">
          <BathindaMark className="size-14" />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-navy-900 md:text-3xl">Sign in to Bathinda 360</h1>
            <p className="mt-1 text-slate-600">Choose how you use the platform. Each role has its own sign-in page.</p>
          </div>
        </div>
        {PITCH.enabled && (
          <div className="flex items-center gap-3 rounded-full border border-brand-100 bg-white py-1.5 pl-1.5 pr-4 shadow-[var(--shadow-card)]">
            <MayorPortrait className="size-10 text-xs" ring={false} />
            <div className="text-sm leading-tight"><p className="text-[11px] font-semibold uppercase tracking-wider text-brand-700">{PITCH.initiativeLabel}</p><p className="font-medium text-navy-900">{PITCH.mayorName}</p></div>
          </div>
        )}
      </div>

      <Link to={`/login/${citizen.key}`} className={cn("group mt-8 flex flex-col gap-4 overflow-hidden rounded-3xl bg-gradient-to-br p-7 text-white shadow-[var(--shadow-pop)] transition hover:-translate-y-0.5 md:flex-row md:items-center", citizen.panel)}>
        <span className="flex size-16 items-center justify-center rounded-2xl bg-white/15"><citizen.icon className="size-8" /></span>
        <span className="flex-1">
          <span className="block text-xs font-semibold uppercase tracking-[0.18em] text-brand-100">{citizen.who}</span>
          <span className="mt-1 block text-2xl font-semibold">{citizen.title}</span>
          <span className="mt-1 block max-w-2xl text-sm text-white/85">{citizen.blurb}</span>
        </span>
        <span className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-brand-700">Continue <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
      </Link>

      <h2 className="mt-10 text-sm font-semibold uppercase tracking-wider text-slate-500">Municipal staff and elected representatives</h2>
      <ul className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {staff.map((p) => (
          <li key={p.key}>
            <Link to={`/login/${p.key}`} className="group flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-[var(--shadow-pop)]">
              <span className={cn("flex size-11 items-center justify-center rounded-xl bg-gradient-to-br text-white", p.panel)}><p.icon className="size-5" /></span>
              <span className="mt-4 text-xs font-medium text-slate-500">{p.who}</span>
              <span className="text-[17px] font-semibold text-navy-900">{p.title}</span>
              <span className="mt-1 flex-1 text-sm text-slate-600">{p.blurb}</span>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-brand-700">Sign in <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-8 text-center text-sm text-slate-600">New resident? <Link to="/register" className="font-medium text-brand-700 hover:underline">Create a citizen account</Link></p>
    </div>
  );
}
