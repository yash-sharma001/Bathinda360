import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { toast } from "sonner";
import { AlertTriangle, Check, CheckCircle2, Copy, Crosshair, ImagePlus, Info, MapPin, Sparkles, X } from "lucide-react";
import { MapView } from "@/components/MapView";
import { StatusBadge } from "@/components/domain";
import { Badge, Button, Callout, Card, Field, Input, Select, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AISuggestion, Category, ComplaintDetail, WardRef } from "@/lib/types";
import { cn, localName } from "@/lib/utils";

const schema = z.object({
  title: z.string().trim().min(5, "At least 5 characters").max(200),
  description: z.string().trim().min(10, "Please describe the issue (at least 10 characters)").max(4000),
  category_id: z.string().optional(),
  address_text: z.string().max(255).optional(),
  landmark: z.string().max(255).optional(),
});
type FormData = z.infer<typeof schema>;

function useDebounced<T>(value: T, ms: number) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

export default function ReportIssue() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [step, setStep] = useState(0);
  const [point, setPoint] = useState<[number, number] | null>(null);
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [created, setCreated] = useState<ComplaintDetail | null>(null);
  const [locating, setLocating] = useState(false);
  const { user } = useAuth();
  const [wardId, setWardId] = useState<string>(user?.ward?.id ?? "");
  const [wardSource, setWardSource] = useState<"profile" | "pin" | "manual" | null>(user?.ward ? "profile" : null);
  const [wardError, setWardError] = useState<string | null>(null);
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<WardRef[]>("/wards"), staleTime: 3600_000 });
  const located = useQuery({
    queryKey: ["ward-locate", point?.[0], point?.[1]],
    queryFn: () => api<{ ward: WardRef | null; message?: string }>("/wards/locate", { query: { lat: point![0], lng: point![1] } }),
    enabled: !!point,
    retry: false,
  });
  const pinWard = located.data?.ward ?? null;
  useEffect(() => {
    // A new pin sets the ward unless the citizen has deliberately chosen one.
    if (pinWard && wardSource !== "manual") { setWardId(pinWard.id); setWardSource("pin"); setWardError(null); }
  }, [pinWard]); // eslint-disable-line react-hooks/exhaustive-deps
  const selectedWard = wards.data?.find((w) => w.id === wardId) ?? null;
  const fileRef = useRef<HTMLInputElement>(null);
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api<Category[]>("/complaint-categories") });
  const { register, handleSubmit, watch, trigger, formState, setValue } = useForm<FormData>({ resolver: zodResolver(schema), defaultValues: { category_id: "" } });
  const title = watch("title") ?? "";
  const description = watch("description") ?? "";
  const categoryId = watch("category_id");
  const dTitle = useDebounced(title, 600);
  const dDesc = useDebounced(description, 600);

  const suggestion = useQuery({
    queryKey: ["suggest", dTitle, dDesc, point?.[0], point?.[1]],
    queryFn: () => api<AISuggestion>("/complaints/suggest", { method: "POST", body: { title: dTitle, description: dDesc, latitude: point?.[0], longitude: point?.[1] } }),
    enabled: dTitle.trim().length >= 5,
    staleTime: 60_000,
  });
  const sug = suggestion.data;
  const chosen = useMemo(() => cats.data?.find((c) => c.id === (categoryId || sug?.category_id)), [cats.data, categoryId, sug]);

  useEffect(() => () => { if (photoUrl) URL.revokeObjectURL(photoUrl); }, [photoUrl]);

  const create = useMutation({
    mutationFn: async (d: FormData) => {
      const c = await api<ComplaintDetail>("/complaints", {
        method: "POST",
        body: { ...d, category_id: d.category_id || null, ward_id: wardId || null, latitude: point?.[0] ?? null, longitude: point?.[1] ?? null },
      });
      if (photo) {
        const fd = new FormData();
        fd.append("file", photo);
        fd.append("kind", "CITIZEN_EVIDENCE");
        try {
          return await api<ComplaintDetail>(`/complaints/${c.id}/attachments`, { method: "POST", body: fd });
        } catch (e) {
          toast.warning(`Complaint saved, but the photo could not be uploaded: ${e instanceof ApiError ? e.message : "error"}`);
        }
      }
      return c;
    },
    onSuccess: (c) => {
      setCreated(c);
      void qc.invalidateQueries({ queryKey: ["complaints"] });
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : t("common.error")),
  });

  const useMyLocation = () => {
    if (!navigator.geolocation) return toast.error("Location is not available on this device");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => { setPoint([p.coords.latitude, p.coords.longitude]); setLocating(false); },
      () => { toast.error("Could not get your location. Please tap the map instead."); setLocating(false); },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };

  const steps = [t("form.step1"), t("form.step2"), t("form.step3")];
  const next = async () => {
    if (step === 0 && !(await trigger(["title", "description"]))) return;
    if (step === 1 && !wardId) { setWardError(t("form.wardRequired")); return; }
    setStep((s) => Math.min(2, s + 1));
  };

  if (created) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Card className="p-8 text-center">
          <span className="mx-auto flex size-14 items-center justify-center rounded-full bg-emerald-50 text-good-text"><CheckCircle2 className="size-7" /></span>
          <h1 className="mt-4 text-xl font-semibold">{t("form.submitted")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("form.reference")}</p>
          <div className="mt-2 inline-flex items-center gap-2 rounded-lg bg-slate-100 px-4 py-2 font-mono text-lg font-semibold">
            {created.reference_no}
            <button aria-label="Copy reference" onClick={() => { void navigator.clipboard?.writeText(created.reference_no); toast.success("Copied"); }}><Copy className="size-4 text-slate-500" /></button>
          </div>
          <div className="mt-4 flex justify-center gap-2"><StatusBadge status={created.status} />{created.ward && <Badge tone="info">{created.ward.name}</Badge>}</div>
          {created.authority === "BDA" && <Callout tone="warning" icon={Info} className="mt-4 text-left">{t("form.bdaNotice")}</Callout>}
          <div className="mt-6 flex justify-center gap-3">
            <Button asChild variant="outline"><Link to="/citizen">{t("nav.citizenHome")}</Link></Button>
            <Button onClick={() => nav(`/citizen/complaints/${created.id}`)}>Track this complaint</Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 md:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">{t("form.title")}</h1>
      <ol className="mt-5 flex items-center gap-2" aria-label="Progress">
        {steps.map((s, i) => (
          <li key={s} className="flex flex-1 items-center gap-2">
            <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold", i < step ? "bg-brand-600 text-white" : i === step ? "bg-navy-900 text-white" : "bg-slate-200 text-slate-500")} aria-current={i === step ? "step" : undefined}>
              {i < step ? <Check className="size-3.5" /> : i + 1}
            </span>
            <span className={cn("text-sm font-medium", i === step ? "text-navy-900" : "text-slate-500")}>{s}</span>
            {i < steps.length - 1 && <span className="mx-2 h-px flex-1 bg-slate-200" />}
          </li>
        ))}
      </ol>

      <form onSubmit={(e) => { if (step < 2) { e.preventDefault(); void next(); return; } void handleSubmit((d) => create.mutate(d))(e); }} className="mt-6" noValidate>
        <Card className="p-6">
          <div className={cn("space-y-5", step !== 0 && "hidden")}>
            <Field label={t("form.whatTitle")} htmlFor="title" error={formState.errors.title?.message}>
              <Input id="title" placeholder={t("form.whatTitlePh")} {...register("title")} aria-invalid={!!formState.errors.title} />
            </Field>
            <Field label={t("form.details")} htmlFor="description" error={formState.errors.description?.message} hint="You can write in English, ਪੰਜਾਬੀ or हिन्दी.">
              <Textarea id="description" rows={5} placeholder={t("form.detailsPh")} {...register("description")} aria-invalid={!!formState.errors.description} />
            </Field>
            {sug && (
              <div className="rounded-xl border border-brand-200 bg-brand-50/60 p-4" aria-live="polite">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Sparkles className="size-4 text-brand-600" />
                  <span className="font-medium text-navy-900">{t("form.suggestion")}:</span>
                  <Badge tone="info">{sug.category_name ?? "Other"}</Badge>
                  <span className="text-xs text-slate-500">{Math.round(sug.confidence * 100)}% confidence · {sug.provider === "rules" ? "rule-based" : sug.provider}</span>
                </div>
                <p className="mt-1.5 text-xs text-slate-600">{t("form.suggestionNote")}</p>
                {sug.category_id && sug.authority === "MC" && categoryId !== sug.category_id && (
                  <Button type="button" size="sm" variant="outline" className="mt-2" onClick={() => setValue("category_id", sug.category_id ?? "", { shouldDirty: true })}>{t("form.useSuggestion")}</Button>
                )}
                {sug.authority === "BDA" && <p className="mt-2 flex items-start gap-1.5 text-xs text-amber-800"><AlertTriangle className="mt-0.5 size-3.5" />{t("form.bdaNotice")}</p>}
              </div>
            )}
            <Field label={t("form.category")} htmlFor="category" optional hint={t("form.categoryRouteHint")}>
              <Select id="category" {...register("category_id")}>
                <option value="">{t("form.categoryAuto")}</option>
                {cats.data?.map((c) => <option key={c.id} value={c.id}>{localName(c)}</option>)}
              </Select>
            </Field>
          </div>

          <div className={cn("space-y-4", step !== 1 && "hidden")}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-slate-600">{t("form.pinHint")}</p>
              <Button type="button" variant="outline" size="sm" onClick={useMyLocation} loading={locating}><Crosshair /> {t("form.useMyLocation")}</Button>
            </div>
            {step === 1 && <MapView pick={(lat, lng) => setPoint([lat, lng])} picked={point} cluster={false} height={360} />}
            {point && <p className="text-xs text-slate-500">Pinned at {point[0].toFixed(5)}, {point[1].toFixed(5)}{pinWard ? ` · ${t("form.wardDetected")}: ${pinWard.name}` : ""}</p>}
            {point && located.data && !located.data.ward && <p className="text-xs text-amber-800">{t("form.wardOutside")}</p>}
            {point && located.error && <p className="text-xs text-amber-800">{located.error instanceof ApiError ? located.error.message : t("form.wardOutside")}</p>}
            <Field label={t("form.ward")} htmlFor="ward" error={wardError ?? undefined} hint={t("form.wardHint")}>
              <div className="flex flex-wrap items-center gap-2">
                <Select id="ward" className="max-w-xs" value={wardId} aria-invalid={!!wardError}
                  onChange={(e) => { setWardId(e.target.value); setWardSource(e.target.value ? "manual" : null); setWardError(null); }}>
                  <option value="">{t("form.wardChoose")}</option>
                  {wards.data?.map((w) => <option key={w.id} value={w.id}>{w.number}. {w.name}{w.is_demo ? " (demo)" : ""}</option>)}
                </Select>
                {wardSource === "pin" && <Badge tone="info"><MapPin className="size-3" />{t("form.wardFromPin")}</Badge>}
                {wardSource === "profile" && <Badge tone="slate">{t("form.wardFromProfile")}</Badge>}
              </div>
              {wardSource === "manual" && pinWard && pinWard.id !== wardId && (
                <p className="mt-1.5 text-xs text-amber-800">Your pin is in {pinWard.name}, but you selected {selectedWard?.name}. The ward you selected will be used.</p>
              )}
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("form.address")} htmlFor="address" optional><Input id="address" {...register("address_text")} /></Field>
              <Field label={t("form.landmark")} htmlFor="landmark" optional><Input id="landmark" {...register("landmark")} /></Field>
            </div>
            {!!sug?.possible_duplicates?.length && (
              <Callout tone="warning" icon={AlertTriangle} title={t("form.duplicates")}>
                <p className="mb-2">{t("form.duplicatesHint")}</p>
                <ul className="space-y-1">
                  {sug.possible_duplicates.map((d) => (
                    <li key={d.complaint_id} className="flex flex-wrap items-center gap-2"><span className="font-mono text-xs">{d.reference_no}</span><span className="font-medium">{d.title}</span>{d.distance_m != null && <span className="text-xs">· {Math.round(d.distance_m)} m away</span>}<StatusBadge status={d.status} /></li>
                  ))}
                </ul>
              </Callout>
            )}
          </div>

          <div className={cn("space-y-5", step !== 2 && "hidden")}>
            <div>
              <p className="text-[13px] font-medium text-navy-800">{t("form.photo")}</p>
              <p className="mt-0.5 text-xs text-slate-500">{t("form.photoHint")}</p>
              <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" data-testid="report-photo"
                onChange={(e) => { const f = e.target.files?.[0]; if (!f) return; if (f.size > 5 * 1024 * 1024) { toast.error("Photo is larger than 5 MB"); return; } setPhoto(f); setPhotoUrl(URL.createObjectURL(f)); }} />
              {photoUrl ? (
                <div className="relative mt-3 w-fit">
                  <img src={photoUrl} alt="Selected" className="h-40 rounded-lg border border-slate-200 object-cover" />
                  <button type="button" className="absolute right-2 top-2 rounded-full bg-white/90 p-1 shadow" onClick={() => { setPhoto(null); setPhotoUrl(null); }} aria-label="Remove photo"><X className="size-4" /></button>
                </div>
              ) : (
                <button type="button" onClick={() => fileRef.current?.click()} className="mt-3 flex h-32 w-full flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 text-sm text-slate-500 hover:border-brand-400 hover:text-brand-600">
                  <ImagePlus className="size-6" /> Add a photo
                </button>
              )}
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <p className="mb-2 font-semibold text-navy-900">{t("form.review")}</p>
              <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[140px_1fr]">
                <dt className="text-slate-500">{t("form.whatTitle")}</dt><dd className="font-medium">{title || "—"}</dd>
                <dt className="text-slate-500">{t("form.category")}</dt><dd>{chosen ? localName(chosen) : "—"} {!categoryId && sug && <span className="text-xs text-slate-500">(suggested — will be reviewed)</span>}</dd>
                <dt className="text-slate-500">{t("form.ward")}</dt><dd>{selectedWard ? `${selectedWard.number}. ${selectedWard.name}` : "—"}</dd>
                <dt className="text-slate-500">{t("form.location")}</dt><dd>{point ? `${point[0].toFixed(5)}, ${point[1].toFixed(5)}` : "Not pinned"}</dd>
                <dt className="text-slate-500">{t("form.photo")}</dt><dd>{photo ? photo.name : "—"}</dd>
              </dl>
            </div>
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-slate-100 pt-5">
            <Button type="button" variant="ghost" onClick={() => (step === 0 ? nav(-1) : setStep(step - 1))}>{t("common.back")}</Button>
            {step < 2 ? (
              <Button key="next" type="button" onClick={next}>{t("common.next")}</Button>
            ) : (
              <Button key="submit" type="submit" size="lg" loading={create.isPending}>{t("form.submit")}</Button>
            )}
          </div>
        </Card>
      </form>
    </div>
  );
}
