import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowLeft, FlaskConical, KeyRound, Smartphone } from "lucide-react";
import { BathindaMark } from "@/components/domain";
import { Badge, Button, Card, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { portalByKey, type Portal } from "@/lib/portals";
import type { Me } from "@/lib/types";
import { cn } from "@/lib/utils";

const pwSchema = z.object({ email: z.string().min(3, "Enter your email"), password: z.string().min(1, "Enter your password") });
type PwData = z.infer<typeof pwSchema>;

function useFinish() {
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  return (me: Me) => {
    const from = loc.state?.from;
    nav(from && !from.startsWith("/login") ? from : homeFor(me), { replace: true });
  };
}

function errorText(e: unknown, fallback: string): { text: string; portal?: string } {
  if (e instanceof ApiError) {
    const portal = e.code === "wrong_portal" ? (e.details as { portal?: string } | undefined)?.portal : undefined;
    return { text: e.message, portal };
  }
  return { text: fallback };
}

function ErrorBox({ err }: { err: { text: string; portal?: string } | null }) {
  if (!err) return null;
  const target = portalByKey(err.portal);
  return (
    <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
      {err.text}
      {target && <> <Link to={`/login/${target.key}`} className="font-semibold underline">Go to {target.title}</Link></>}
    </div>
  );
}

function PasswordForm({ portal }: { portal: Portal }) {
  const { t } = useTranslation();
  const { login } = useAuth();
  const finish = useFinish();
  const [err, setErr] = useState<{ text: string; portal?: string } | null>(null);
  const { register, handleSubmit, setValue, formState } = useForm<PwData>({ resolver: zodResolver(pwSchema) });
  const onSubmit = async (d: PwData) => {
    setErr(null);
    try {
      finish(await login(d.email, d.password, portal.key));
    } catch (e) {
      setErr(errorText(e, t("common.error")));
    }
  };
  return (
    <>
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <Field label={t("auth.email")} htmlFor="email" error={formState.errors.email?.message}>
          <Input id="email" type="email" autoComplete="username" {...register("email")} aria-invalid={!!formState.errors.email} />
        </Field>
        <Field label={t("auth.password")} htmlFor="password" error={formState.errors.password?.message}>
          <Input id="password" type="password" autoComplete="current-password" {...register("password")} aria-invalid={!!formState.errors.password} />
        </Field>
        <ErrorBox err={err} />
        <Button type="submit" className="w-full" size="lg" loading={formState.isSubmitting}>{t("common.signIn")}</Button>
      </form>
      <DemoAccounts portal={portal} onUse={(email, password) => { setValue("email", email); setValue("password", password); void handleSubmit(onSubmit)(); }} />
    </>
  );
}

function OtpForm() {
  const { loginOtp } = useAuth();
  const finish = useFinish();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState<{ demo_code?: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ text: string } | null>(null);
  const valid = /^\+?[0-9]{10,13}$/.test(phone.replace(/\s/g, ""));

  const request = async () => {
    setErr(null); setBusy(true);
    try {
      setSent(await api<{ demo_code?: string; message: string }>("/auth/otp/request", { method: "POST", body: { phone: phone.replace(/\s/g, "") } }));
    } catch (e) { setErr(errorText(e, "Could not send a code")); } finally { setBusy(false); }
  };
  const verify = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setBusy(true);
    try { finish(await loginOtp(phone.replace(/\s/g, ""), code)); } catch (e2) { setErr(errorText(e2, "Could not sign in")); } finally { setBusy(false); }
  };

  return (
    <form onSubmit={verify} className="space-y-4" noValidate>
      <Field label="Mobile number" htmlFor="phone" hint="The number you registered with">
        <div className="flex gap-2">
          <span className="flex items-center rounded-lg border border-slate-200 bg-slate-50 px-3 text-sm text-slate-600">+91</span>
          <Input id="phone" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => { setPhone(e.target.value); setSent(null); }} placeholder="98XXXXXXXX" />
        </div>
      </Field>
      {!sent ? (
        <Button type="button" className="w-full" size="lg" disabled={!valid} loading={busy} onClick={request}><Smartphone />Send one-time code</Button>
      ) : (
        <>
          {sent.demo_code && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 demo-hatch">
              <FlaskConical className="mt-0.5 size-4 shrink-0" />
              <span><b>DEMO MODE — no SMS was sent.</b> Your code is <span data-testid="demo-otp" className="font-mono text-base font-bold tracking-widest">{sent.demo_code}</span></span>
            </div>
          )}
          <Field label="6-digit code" htmlFor="otp">
            <Input id="otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} className="font-mono text-lg tracking-[0.5em]" />
          </Field>
          <Button type="submit" className="w-full" size="lg" disabled={code.length !== 6} loading={busy}>Verify and sign in</Button>
          <button type="button" className="w-full text-sm text-brand-700 hover:underline" onClick={request}>Send a new code</button>
        </>
      )}
      <ErrorBox err={err} />
      <p className="text-xs text-slate-500">Demo citizen mobile: <button type="button" className="font-mono font-medium text-brand-700 hover:underline" onClick={() => { setPhone("9000000001"); setSent(null); }}>9000000001</button></p>
    </form>
  );
}

function DemoAccounts({ portal, onUse }: { portal: Portal; onUse: (email: string, password: string) => void }) {
  return (
    <div className="mt-6 rounded-xl border border-dashed border-amber-300 bg-amber-50/50 p-3">
      <div className="mb-2 flex items-center justify-between"><p className="text-xs font-semibold text-amber-900">Demo account{portal.demo.length > 1 ? "s" : ""}</p><Badge tone="demo" className="text-[10px]">DEV ONLY</Badge></div>
      <ul className="space-y-1.5">
        {portal.demo.map((a) => (
          <li key={a.email} className="flex items-center justify-between gap-2">
            <span className="min-w-0"><span className="block truncate text-sm font-medium text-navy-900">{a.label}</span><span className="block truncate text-xs text-slate-500">{a.email}</span></span>
            <Button size="sm" variant="outline" onClick={() => onUse(a.email, a.password)}>Use</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function PortalLogin() {
  const { portal: key } = useParams();
  const portal = portalByKey(key);
  const [mode, setMode] = useState<"otp" | "password">("otp");
  if (!portal) return <Navigate to="/login" replace />;
  const isCitizen = portal.key === "citizen";

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 md:px-6">
      <Link to="/login" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-navy-800"><ArrowLeft className="size-4" />All sign-in options</Link>
      <Card className="grid overflow-hidden md:grid-cols-[1fr_1.1fr]">
        <div className={cn("relative flex flex-col justify-between gap-8 bg-gradient-to-br p-8 text-white", portal.panel)}>
          <div>
            <BathindaMark className="size-11" />
            <p className={cn("mt-8 text-xs font-semibold uppercase tracking-[0.18em]", portal.accent)}>{portal.who}</p>
            <h1 className="mt-1 text-3xl font-semibold tracking-tight">{portal.title}</h1>
            <p className="mt-3 text-sm leading-relaxed text-white/85">{portal.blurb}</p>
          </div>
          <div className="flex items-center gap-3 rounded-xl bg-white/10 p-3 text-xs text-white/85">
            <portal.icon className="size-8 shrink-0" />
            <span>This page only accepts {isCitizen ? "citizen" : portal.title.toLowerCase()} accounts. Using a different role? <Link to="/login" className="font-semibold underline">Choose another sign-in</Link>.</span>
          </div>
        </div>
        <div className="p-8">
          {isCitizen && (
            <div className="mb-6 grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1" role="tablist" aria-label="Sign-in method">
              {([["otp", "Mobile OTP", Smartphone], ["password", "Email & password", KeyRound]] as const).map(([m, label, Icon]) => (
                <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
                  className={cn("flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition", mode === m ? "bg-white text-navy-900 shadow-sm" : "text-slate-500 hover:text-navy-800")}>
                  <Icon className="size-4" />{label}
                </button>
              ))}
            </div>
          )}
          <h2 className="mb-5 text-lg font-semibold text-navy-900">{isCitizen && mode === "otp" ? "Sign in with your mobile" : "Sign in"}</h2>
          {isCitizen && mode === "otp" ? <OtpForm /> : <PasswordForm portal={portal} />}
          {isCitizen && <p className="mt-6 text-sm text-slate-600">New to Bathinda 360? <Link to="/register" className="font-medium text-brand-700 hover:underline">Create an account</Link></p>}
        </div>
      </Card>
    </div>
  );
}
