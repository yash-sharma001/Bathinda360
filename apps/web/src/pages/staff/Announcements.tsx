import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Megaphone, Send, Undo2, Users } from "lucide-react";
import { Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, DialogContent, Dialog, EmptyState, ErrorState, Field, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { UpdateCard } from "@/components/updates";
import { api, ApiError } from "@/lib/api";
import type { CityUpdate, Ward } from "@/lib/types";

type StaffList = { items: CityUpdate[]; total: number; categories: { code: string; label: string }[]; issuer: string; fixed_ward: { id: string; number: number; name: string } | null };

const schema = z.object({
  title: z.string().trim().min(5, "At least 5 characters").max(160),
  body: z.string().trim().min(10, "At least 10 characters").max(2000),
  category: z.string().min(1, "Choose a topic"),
  severity: z.enum(["INFO", "ADVISORY", "URGENT"]),
  ward_id: z.string(),
  valid_hours: z.string(),
  link_url: z.string().trim().refine((v) => !v || v.startsWith("https://"), "Must start with https://"),
});
type Data = z.infer<typeof schema>;

const VALIDITY = [
  { v: "", l: "No end date" }, { v: "12", l: "12 hours" }, { v: "24", l: "1 day" }, { v: "72", l: "3 days" }, { v: "168", l: "1 week" }, { v: "720", l: "30 days" },
];

export default function Announcements() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["announcements"], queryFn: () => api<StaffList>("/announcements") });
  const wards = useQuery({ queryKey: ["wards"], queryFn: () => api<Ward[]>("/wards"), staleTime: 3_600_000 });
  const [confirm, setConfirm] = useState<Data | null>(null);
  const { register, handleSubmit, reset, control, formState } = useForm<Data>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", body: "", category: "", severity: "INFO", ward_id: "", valid_hours: "72", link_url: "" },
  });
  const v = useWatch({ control });
  const fixed = list.data?.fixed_ward;

  const publish = useMutation({
    mutationFn: (d: Data) => api<CityUpdate>("/announcements", {
      method: "POST",
      body: {
        title: d.title, body: d.body, category: d.category, severity: d.severity,
        ward_id: fixed ? fixed.id : d.ward_id || null,
        valid_until: d.valid_hours ? new Date(Date.now() + Number(d.valid_hours) * 3_600_000).toISOString() : null,
        link_url: d.link_url || null,
      },
    }),
    onSuccess: (a) => {
      toast.success(`Published. ${a.recipients_count} resident${a.recipients_count === 1 ? "" : "s"} notified in the app.`);
      setConfirm(null);
      reset();
      qc.invalidateQueries({ queryKey: ["announcements"] });
      qc.invalidateQueries({ queryKey: ["public", "updates"] });
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not publish"),
  });
  const withdraw = useMutation({
    mutationFn: (id: string) => api<CityUpdate>(`/announcements/${id}/withdraw`, { method: "POST" }),
    onSuccess: () => { toast.success("Update withdrawn"); qc.invalidateQueries({ queryKey: ["announcements"] }); qc.invalidateQueries({ queryKey: ["public", "updates"] }); },
  });

  const cats = list.data?.categories ?? [];
  const wardObj = fixed ?? wards.data?.find((w) => w.id === v.ward_id) ?? null;
  const preview: CityUpdate = {
    id: "preview", title: v.title || "Your headline", body: v.body || "The message residents will read.", category: v.category || "GENERAL",
    category_label: cats.find((c) => c.code === v.category)?.label ?? "General", severity: (v.severity ?? "INFO") as CityUpdate["severity"],
    issuer: list.data?.issuer ?? "…", ward: wardObj ? { id: wardObj.id, number: wardObj.number, name: wardObj.name } : null,
    published_at: new Date().toISOString(), valid_until: null, link_url: v.link_url || null, status: "PUBLISHED", active: true, is_demo: false,
  };

  return (
    <div>
      <PageHeader eyebrow="Info Center" title="City updates" subtitle="Publish official updates to residents. They appear in the public Bathinda Info Center and in residents' Notification Center." />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_1fr]">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2"><Megaphone className="size-4 text-brand-600" />New update</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit((d) => setConfirm(d))} className="space-y-4" noValidate>
              <Field label="Headline" htmlFor="title" error={formState.errors.title?.message}><Input id="title" {...register("title")} maxLength={160} /></Field>
              <Field label="Message" htmlFor="body" error={formState.errors.body?.message} hint="Say what, where, when, and what residents should do.">
                <Textarea id="body" rows={5} {...register("body")} maxLength={2000} />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Topic" htmlFor="category" error={formState.errors.category?.message}>
                  <Select id="category" {...register("category")}><option value="">Choose…</option>{cats.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}</Select>
                </Field>
                <Field label="Importance" htmlFor="severity">
                  <Select id="severity" {...register("severity")}>
                    <option value="INFO">Information</option><option value="ADVISORY">Advisory</option><option value="URGENT">Urgent (safety)</option>
                  </Select>
                </Field>
                <Field label="Who should get it" htmlFor="ward_id" hint={fixed ? "Councillors publish to their own ward." : undefined}>
                  {fixed ? <Input id="ward_id" disabled value={`Ward ${String(fixed.number).padStart(2, "0")} · ${fixed.name}`} /> : (
                    <Select id="ward_id" {...register("ward_id")}>
                      <option value="">All of Bathinda (city-wide)</option>
                      {wards.data?.map((w) => <option key={w.id} value={w.id}>Ward {String(w.number).padStart(2, "0")} · {w.name}</option>)}
                    </Select>
                  )}
                </Field>
                <Field label="Show until" htmlFor="valid_hours">
                  <Select id="valid_hours" {...register("valid_hours")}>{VALIDITY.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}</Select>
                </Field>
              </div>
              <Field label="Official link" htmlFor="link_url" optional error={formState.errors.link_url?.message}><Input id="link_url" placeholder="https://" {...register("link_url")} /></Field>
              {v.severity === "URGENT" && (
                <Callout tone="warning" title="Urgent updates reach every resident in scope">Residents cannot mute urgent updates. Use this only for safety matters.</Callout>
              )}
              <Button type="submit" className="w-full" size="lg"><Send />Review and publish</Button>
            </form>
          </CardContent>
        </Card>
        <div className="space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Preview: how residents will see it</p>
          <UpdateCard u={preview} />
          <Callout tone="slate" title="Published updates cannot be edited">
            So that the record of what residents were told is kept, a mistaken update must be withdrawn and a corrected one published.
          </Callout>
        </div>
      </div>

      <h2 className="mb-3 mt-10 text-lg font-semibold text-navy-900">Published updates</h2>
      {list.error ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : !list.data ? <Skeleton className="h-40" /> : list.data.items.length === 0 ? (
        <EmptyState icon={Megaphone} title="No updates yet" body="Updates you can manage will be listed here." />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {list.data.items.map((u) => (
            <UpdateCard key={u.id} u={u} actions={
              <div className="flex items-center justify-between gap-2">
                <Badge tone="slate"><Users className="size-3" />{u.recipients_count} notified in-app</Badge>
                {u.can_withdraw && (
                  <Button size="sm" variant="outline" loading={withdraw.isPending && withdraw.variables === u.id}
                    onClick={() => { if (window.confirm("Withdraw this update? It will be removed from the Info Center and marked as withdrawn.")) withdraw.mutate(u.id); }}>
                    <Undo2 />Withdraw
                  </Button>
                )}
              </div>
            } />
          ))}
        </div>
      )}

      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent title="Publish this update?" description="It will be public immediately and residents in scope will be notified.">
          {confirm && <UpdateCard u={preview} />}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirm(null)}>Back</Button>
            <Button loading={publish.isPending} onClick={() => confirm && publish.mutate(confirm)}><Send />Publish now</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
