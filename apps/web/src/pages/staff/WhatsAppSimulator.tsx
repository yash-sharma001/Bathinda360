import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Camera, CheckCheck, MapPin, MessageCircle, RotateCcw, Send, Smartphone } from "lucide-react";
import { MapView } from "@/components/MapView";
import { Badge, Button, Callout, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, PageHeader, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { cn, relTime } from "@/lib/utils";

type Contact = { phone: string; name: string; role: string; hint: string; registered: boolean; opted_in: boolean; last_message: string | null; last_at: string | null };
type Msg = { id: string; direction: "IN" | "OUT"; kind: string; body: string; buttons: { id: string; title: string }[]; status: string; created_at: string };
type Status = { mode: string; label: string; credentials_configured: boolean; live_tested: boolean; messages?: { direction: string; status: string; count: number }[] };

const fmtPhone = (p: string) => `+${p.slice(0, 2)} ${p.slice(2, 7)} ${p.slice(7)}`;

/** WhatsApp-style formatting: *bold*, line breaks and links. */
function Body({ text }: { text: string }) {
  const parts = text.split(/(\*[^*\n]+\*|https?:\/\/\S+|\/(?:app|citizen|info|services)\/\S*)/g);
  return (
    <span className="whitespace-pre-wrap break-words">
      {parts.map((p, i) => p.startsWith("*") && p.endsWith("*") && p.length > 2 ? <b key={i}>{p.slice(1, -1)}</b>
        : /^(https?:\/\/|\/)/.test(p) ? <a key={i} href={p} target="_blank" rel="noopener noreferrer" className="text-sky-700 underline">{p}</a>
          : <span key={i}>{p}</span>)}
    </span>
  );
}

function send(form: Record<string, string | Blob | undefined>) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(form)) if (v !== undefined) fd.append(k, v);
  return api<{ phone: string; messages: Msg[] }>("/whatsapp/simulator/send", { method: "POST", body: fd });
}

function Phone({ contact }: { contact: Contact }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [pinOpen, setPinOpen] = useState(false);
  const [pin, setPin] = useState<[number, number] | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const key = ["wa-thread", contact.phone];
  const thread = useQuery({ queryKey: key, queryFn: () => api<{ messages: Msg[] }>("/whatsapp/simulator/messages", { query: { phone: contact.phone } }), refetchInterval: 5000 });
  const m = useMutation({
    mutationFn: send,
    onSuccess: (d) => { qc.setQueryData(key, d); void qc.invalidateQueries({ queryKey: ["wa-contacts"] }); setText(""); },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not send"),
  });
  const reset = useMutation({
    mutationFn: () => { const fd = new FormData(); fd.append("phone", contact.phone); return api("/whatsapp/simulator/reset", { method: "POST", body: fd }); },
    onSuccess: () => toast.success("Conversation state reset"),
  });
  const msgs = thread.data?.messages ?? [];
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [msgs.length]);

  return (
    <div className="mx-auto flex h-[680px] w-full max-w-[400px] flex-col overflow-hidden rounded-[2rem] border-[10px] border-navy-950 bg-[#efeae2] shadow-xl" data-testid="wa-phone">
      <div className="flex items-center gap-3 bg-[#075e54] px-4 py-3 text-white">
        <span className="flex size-9 items-center justify-center rounded-full bg-white/15"><MessageCircle className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold">Bathinda 360</div>
          <div className="truncate text-[11px] text-white/75">You are {contact.name} · {fmtPhone(contact.phone)}</div>
        </div>
        <button aria-label="Reset conversation" title="Reset conversation state" onClick={() => reset.mutate()} className="rounded p-1 hover:bg-white/10"><RotateCcw className="size-4" /></button>
      </div>
      <div className="flex-1 space-y-2 overflow-y-auto px-3 py-3 text-[13px]" data-testid="wa-thread">
        <div className="mx-auto w-fit rounded-md bg-amber-100 px-2 py-1 text-center text-[10px] text-amber-900">DEMO — simulated chat. Nothing is sent to WhatsApp.</div>
        {thread.isLoading && <Skeleton className="h-24" />}
        {msgs.length === 0 && !thread.isLoading && <p className="py-10 text-center text-xs text-slate-500">No messages yet. Say <b>hi</b> to start.</p>}
        {msgs.map((x) => (
          <div key={x.id} className={cn("flex flex-col", x.direction === "IN" ? "items-end" : "items-start")}>
            <div className={cn("max-w-[85%] rounded-lg px-2.5 py-1.5 shadow-sm", x.direction === "IN" ? "rounded-tr-none bg-[#d9fdd3]" : "rounded-tl-none bg-white")}>
              <Body text={x.body} />
              <div className="mt-0.5 flex items-center justify-end gap-1 text-[10px] text-slate-400">
                {relTime(x.created_at)}{x.direction === "IN" && <CheckCheck className="size-3 text-sky-500" />}
                {x.direction === "OUT" && x.status !== "SIMULATED_NOT_SENT" && <span className="text-red-600">{x.status}</span>}
              </div>
            </div>
            {x.direction === "OUT" && x.buttons.length > 0 && (
              <div className="mt-1 flex max-w-[85%] flex-col gap-1">
                {x.buttons.map((b) => (
                  <button key={b.id} disabled={m.isPending} onClick={() => m.mutate({ phone: contact.phone, button_id: b.id, button_title: b.title })}
                    className="rounded-lg bg-white px-3 py-1.5 text-center text-[13px] font-medium text-[#027eb5] shadow-sm hover:bg-slate-50 disabled:opacity-50">{b.title}</button>
                ))}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <form className="flex items-center gap-1.5 bg-[#f0f2f5] px-2 py-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) m.mutate({ phone: contact.phone, text }); }}>
        <button type="button" aria-label="Share location" title="Share location" onClick={() => setPinOpen(true)} className="rounded-full p-2 text-slate-600 hover:bg-slate-200"><MapPin className="size-5" /></button>
        <button type="button" aria-label="Send photo" title="Send photo" onClick={() => fileRef.current?.click()} className="rounded-full p-2 text-slate-600 hover:bg-slate-200"><Camera className="size-5" /></button>
        <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" data-testid="wa-photo"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) m.mutate({ phone: contact.phone, file: f }); e.target.value = ""; }} />
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message" aria-label="Message"
          className="min-w-0 flex-1 rounded-full border-0 bg-white px-3 py-2 text-sm outline-none" />
        <button type="submit" aria-label="Send" disabled={m.isPending || !text.trim()} className="rounded-full bg-[#00a884] p-2 text-white disabled:opacity-50"><Send className="size-4" /></button>
      </form>
      <Dialog open={pinOpen} onOpenChange={setPinOpen}>
        <DialogContent title="Share a location" description="Tap the map to drop a pin, as a resident would share their location on WhatsApp.">
          <MapView pick={(lat, lng) => setPin([lat, lng])} picked={pin} cluster={false} height={320} />
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setPinOpen(false)}>Cancel</Button>
            <Button disabled={!pin} onClick={() => { if (pin) m.mutate({ phone: contact.phone, latitude: String(pin[0]), longitude: String(pin[1]) }); setPinOpen(false); setPin(null); }}>Send location</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default function WhatsAppSimulator() {
  const status = useQuery({ queryKey: ["wa-status"], queryFn: () => api<Status>("/whatsapp/status") });
  const contacts = useQuery({ queryKey: ["wa-contacts"], queryFn: () => api<Contact[]>("/whatsapp/simulator/contacts"), enabled: status.data?.mode === "demo", refetchInterval: 10_000 });
  const [phone, setPhone] = useState<string | null>(null);
  const list = contacts.data ?? [];
  const current = list.find((c) => c.phone === phone) ?? list[0];
  const reports = useMutation({
    mutationFn: () => api<{ month: string; sent: number }>("/whatsapp/ward-reports/send", { method: "POST", body: { all_wards: true } }),
    onSuccess: (r) => toast.success(`${r.sent} ward report(s) for ${r.month} queued in the simulator`),
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not send reports"),
  });

  return (
    <div>
      <PageHeader title="WhatsApp" subtitle="Citizens report and track complaints, officers get jobs and close them with photo proof, and councillors confirm work and get monthly ward reports — all on WhatsApp." />
      {status.data && status.data.mode !== "demo" ? (
        <Callout tone="info" icon={Smartphone} title={`WhatsApp mode: ${status.data.label}`}>The simulator is only available in demo mode.</Callout>
      ) : (<>
        <Callout tone="demo" icon={Smartphone} title="Demo mode — WhatsApp is not connected" className="mb-5">
          Messages stay inside Bathinda 360 and nothing is sent to anyone's phone. Going live needs a WhatsApp Business account verified by Meta,
          a dedicated phone number, approved message templates and the access credentials — the integration is built for Meta's WhatsApp Cloud API
          but has not been tested with live credentials.
        </Callout>
        <div className="grid gap-5 lg:grid-cols-[300px_1fr_300px]">
          <Card>
            <CardHeader><CardTitle>Chat as…</CardTitle></CardHeader>
            <CardContent className="space-y-1 px-2">
              {contacts.isLoading && <Skeleton className="h-40" />}
              {list.map((c) => (
                <button key={c.phone} onClick={() => setPhone(c.phone)} data-testid={`wa-contact-${c.phone}`}
                  className={cn("w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50", current?.phone === c.phone && "bg-brand-50 ring-1 ring-brand-200")}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-navy-900">{c.name}</span>
                    {c.opted_in && <Badge tone="good" className="text-[10px]">WhatsApp on</Badge>}
                  </div>
                  <div className="text-[11px] text-slate-500">{c.hint} · {fmtPhone(c.phone)}</div>
                  {c.last_message && <div className="mt-0.5 truncate text-[11px] text-slate-400">{c.last_message} · {relTime(c.last_at)}</div>}
                </button>
              ))}
            </CardContent>
          </Card>
          <div>{current ? <Phone key={current.phone} contact={current} /> : <Skeleton className="mx-auto h-[680px] max-w-[400px]" />}</div>
          <div className="space-y-5">
            <Card>
              <CardHeader><CardTitle>Try it</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-sm text-slate-600">
                <p><b>Citizen:</b> say <i>hi</i>, choose <i>1</i>, pick a category, describe the problem, share a location (pin) or type a ward number, then send a photo or <i>skip</i>.</p>
                <p><b>Field officer:</b> the new job arrives with the citizen's name, phone and directions. Tap <i>Start work</i>, then <i>Mark work done</i> and send an after-work photo.</p>
                <p><b>Citizen or councillor:</b> answer <i>Is it fixed?</i> with the buttons. It is not closed until they confirm.</p>
                <p><b>New number:</b> registration with consent. Send <i>STOP</i> to switch WhatsApp off.</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Monthly ward reports</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-sm text-slate-600">
                <p>Every councillor gets last month's figures for their ward on the 1st of each month: complaints received and resolved, deadline compliance, rating, open and overdue work and the top issues.</p>
                <Button variant="outline" className="w-full" loading={reports.isPending} onClick={() => reports.mutate()}>Send last month's reports now</Button>
              </CardContent>
            </Card>
          </div>
        </div>
      </>)}
    </div>
  );
}
