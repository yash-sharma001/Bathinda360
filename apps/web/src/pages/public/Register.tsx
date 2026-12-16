import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ShieldCheck } from "lucide-react";
import { Button, Callout, Card, Field, Input, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import i18n from "@/lib/i18n";
import type { Ward } from "@/lib/types";

const schema = z.object({
  full_name: z.string().min(2, "Enter your name").max(150),
  email: z.string().email("Enter a valid email"),
  phone: z.string().regex(/^\+?[0-9]{10,13}$/, "Enter a 10-digit mobile number").or(z.literal("")).optional(),
  password: z.string().min(8, "At least 8 characters").regex(/[A-Za-z]/, "Include a letter").regex(/[0-9]/, "Include a number"),
  ward_id: z.string().optional(),
  consent: z.literal(true, { message: "Consent is required to register" }),
});
type FormData = z.infer<typeof schema>;

export default function Register() {
  const { t } = useTranslation();
  const { register: doRegister } = useAuth();
  const nav = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards") });
  const { register, handleSubmit, formState } = useForm<FormData>({ resolver: zodResolver(schema) });

  const onSubmit = async (d: FormData) => {
    setError(null);
    try {
      await doRegister({ ...d, phone: d.phone || null, ward_id: d.ward_id || null, preferred_language: i18n.language });
      nav("/citizen", { replace: true });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.error"));
    }
  };
  const e = formState.errors;

  return (
    <div className="mx-auto max-w-xl px-4 py-12">
      <Card className="p-7">
        <h1 className="text-xl font-semibold">{t("auth.registerTitle")}</h1>
        <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
          <Field label={t("auth.fullName")} htmlFor="full_name" error={e.full_name?.message}><Input id="full_name" {...register("full_name")} aria-invalid={!!e.full_name} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("auth.email")} htmlFor="email" error={e.email?.message}><Input id="email" type="email" {...register("email")} aria-invalid={!!e.email} /></Field>
            <Field label={t("auth.phone")} htmlFor="phone" error={e.phone?.message} optional><Input id="phone" inputMode="tel" {...register("phone")} /></Field>
          </div>
          <Field label={t("auth.password")} htmlFor="password" error={e.password?.message} hint="At least 8 characters with letters and numbers."><Input id="password" type="password" autoComplete="new-password" {...register("password")} aria-invalid={!!e.password} /></Field>
          <Field label={t("common.ward")} htmlFor="ward" optional>
            <Select id="ward" {...register("ward_id")}>
              <option value="">—</option>
              {wards.data?.map((w) => <option key={w.id} value={w.id}>{w.number}. {w.name}{w.is_demo ? " (demo)" : ""}</option>)}
            </Select>
          </Field>
          <label className="flex gap-3 rounded-lg border border-slate-200 p-3 text-sm text-slate-700">
            <input type="checkbox" className="mt-0.5 size-4 accent-brand-600" {...register("consent")} />
            <span>{t("auth.consent")} <Link to="/privacy" className="text-brand-600 underline" target="_blank">Privacy notice</Link></span>
          </label>
          {e.consent && <p role="alert" className="text-xs font-medium text-red-600">{e.consent.message}</p>}
          <Callout icon={ShieldCheck}>{t("auth.privacy")}</Callout>
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <Button type="submit" size="lg" className="w-full" loading={formState.isSubmitting}>{t("common.register")}</Button>
        </form>
        <p className="mt-5 text-sm text-slate-600">{t("auth.haveAccount")} <Link to="/login/citizen" className="font-medium text-brand-600 hover:underline">{t("common.signIn")}</Link></p>
      </Card>
    </div>
  );
}
