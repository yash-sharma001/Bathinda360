import { Link } from "react-router-dom";
import { Bell, CheckCircle2, Download, MapPin, Megaphone, MoreVertical, PlusSquare, Share, Smartphone, WifiOff } from "lucide-react";
import { BathindaMark } from "@/components/domain";
import { Badge, Button, Callout, Card } from "@/components/ui";
import { useInstallApp } from "@/lib/pwa";

const FEATURES = [
  { icon: MapPin, title: "Report with photo and location", body: "Use your phone's camera and GPS. The complaint goes to the right ward and department." },
  { icon: Bell, title: "Notifications", body: "Follow your complaint until it is fixed, and get city and ward updates for your area." },
  { icon: Megaphone, title: "Bathinda Info Center", body: "Official updates, emergency helplines and links to municipal services." },
  { icon: WifiOff, title: "Works on weak connections", body: "Opens quickly and shows the last known city updates when you are offline." },
];

function Step({ n, children }: { n: number; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">{n}</span>
      <span className="text-sm text-slate-700">{children}</span>
    </li>
  );
}

export default function GetApp() {
  const app = useInstallApp();
  return (
    <div>
      <section className="bg-gradient-to-br from-navy-900 via-navy-950 to-navy-950 text-white">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-12 md:grid-cols-[1.1fr_1fr] md:px-6">
          <div>
            <Badge tone="accent" className="mb-4">Android · iPhone · Desktop</Badge>
            <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">The Bathinda 360 app</h1>
            <p className="mt-3 max-w-xl text-navy-200">
              Install Bathinda 360 on your phone's home screen. It opens full-screen like any other app. There is nothing to download from an app store, and it updates itself.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              {app.installed ? (
                <span className="inline-flex items-center gap-2 rounded-xl bg-good/15 px-4 py-3 font-medium text-emerald-300"><CheckCircle2 className="size-5" />Installed: you are using the app</span>
              ) : app.canPrompt ? (
                <Button size="lg" onClick={() => void app.install()}><Download />Install the app</Button>
              ) : (
                <span className="rounded-xl bg-white/10 px-4 py-3 text-sm text-navy-100">
                  {app.ios ? "On iPhone: follow the steps below in Safari." : "Use your browser menu → “Install app” or “Add to Home screen” (steps below)."}
                </span>
              )}
              <Button asChild size="lg" variant="outline" className="border-white/25 bg-transparent text-white hover:bg-white/10"><Link to="/citizen/report">Report an issue</Link></Button>
            </div>
          </div>
          <div className="mx-auto">
            <div className="relative h-[420px] w-[210px] rounded-[2.2rem] border-[6px] border-navy-700 bg-slate-50 shadow-2xl">
              <div className="absolute inset-x-0 top-0 flex h-20 items-end justify-center rounded-t-[1.8rem] bg-gradient-to-b from-brand-500 to-brand-600 pb-3">
                <span className="text-sm font-semibold text-white">Bathinda 360</span>
              </div>
              <div className="absolute inset-x-3 top-24 space-y-2">
                {["Streetlight not working", "Garbage not collected", "Water supply advisory"].map((t, i) => (
                  <div key={t} className="rounded-xl bg-white p-2.5 shadow-sm">
                    <div className="h-1.5 w-12 rounded bg-brand-200" />
                    <p className="mt-1.5 text-[11px] font-medium text-navy-900">{t}</p>
                    <p className="text-[9px] text-slate-400">{["In progress", "Resolved", "City update"][i]}</p>
                  </div>
                ))}
              </div>
              <div className="absolute inset-x-0 bottom-0 flex h-12 items-center justify-around rounded-b-[1.8rem] border-t border-slate-200 bg-white">
                <BathindaMark className="size-6" />
                <span className="flex size-9 -translate-y-3 items-center justify-center rounded-full bg-brand-600 text-white shadow-lg"><PlusSquare className="size-4" /></span>
                <Bell className="size-5 text-slate-400" />
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-6xl px-4 py-10 md:px-6">
        {!app.secure && (
          <Callout tone="warning" className="mb-6" title="Installing needs a secure (https) address">
            Phones only allow installing from an https:// address (or this computer's own localhost). For the demo, open Bathinda 360 from its https demo server on the phone.
          </Callout>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          <Card className="p-6">
            <p className="flex items-center gap-2 font-semibold text-navy-900"><Smartphone className="size-5 text-brand-600" />Android (Chrome, Edge, Samsung Internet)</p>
            <ol className="mt-4 space-y-3">
              <Step n={1}>Open Bathinda 360 in the browser.</Step>
              <Step n={2}>Tap <b>Install the app</b> on this page, or the menu <MoreVertical className="inline size-4" /> → <b>Install app</b> / <b>Add to Home screen</b>.</Step>
              <Step n={3}>Open <b>Bathinda 360</b> from your home screen.</Step>
            </ol>
          </Card>
          <Card className="p-6">
            <p className="flex items-center gap-2 font-semibold text-navy-900"><Smartphone className="size-5 text-brand-600" />iPhone and iPad (Safari)</p>
            <ol className="mt-4 space-y-3">
              <Step n={1}>Open Bathinda 360 in <b>Safari</b>.</Step>
              <Step n={2}>Tap <b>Share</b> <Share className="inline size-4" />, then <b>Add to Home Screen</b> <PlusSquare className="inline size-4" />.</Step>
              <Step n={3}>Tap <b>Add</b>, then open it from your home screen.</Step>
            </ol>
          </Card>
        </div>

        <h2 className="mt-10 text-xl font-semibold text-navy-900">What you can do in the app</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <Card key={f.title} className="p-5">
              <span className="flex size-10 items-center justify-center rounded-xl bg-brand-50 text-brand-700"><f.icon className="size-5" /></span>
              <p className="mt-3 font-semibold text-navy-900">{f.title}</p>
              <p className="mt-1 text-sm text-slate-600">{f.body}</p>
            </Card>
          ))}
        </div>
        <p className="mt-6 text-xs text-slate-500">
          Staff (field officers, department heads, councillors, the Mayor's Office) use the same app and sign in on their own role's page. Complaints and personal details are not kept on the phone for offline use; only public city updates are cached.
        </p>
      </div>
    </div>
  );
}
