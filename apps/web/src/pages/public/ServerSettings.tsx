import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Server, WifiOff } from "lucide-react";
import { BathindaMark } from "@/components/domain";
import { Button, Callout, Card, Field, Input } from "@/components/ui";
import { serverOrigin, setServerOrigin, testServer } from "@/lib/native";

/** Android app: which Bathinda 360 server to connect to. Shown on first launch if none is set. */
export default function ServerSettings({ firstRun = false }: { firstRun?: boolean }) {
  const nav = useNavigate();
  const [value, setValue] = useState(serverOrigin());
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null);
  const save = async () => {
    setBusy(true);
    const r = await testServer(value);
    setResult(r);
    setBusy(false);
    if (r.ok) {
      setServerOrigin(value);
      if (firstRun) window.location.replace("/");
      else setTimeout(() => nav("/", { replace: true }), 600);
    }
  };
  return (
    <div className="mx-auto flex min-h-[70vh] max-w-md flex-col justify-center px-4 py-10">
      <div className="mb-6 flex items-center gap-3"><BathindaMark className="size-12" /><div><p className="text-lg font-semibold text-navy-900">Bathinda 360</p><p className="text-sm text-slate-500">App connection</p></div></div>
      <Card className="p-5">
        <p className="flex items-center gap-2 font-semibold text-navy-900"><Server className="size-4 text-brand-600" />Server address</p>
        <p className="mt-1 text-sm text-slate-600">The address of the Bathinda 360 server this app should use.</p>
        <div className="mt-4">
          <Field label="Address" htmlFor="server" hint="For the demo: the computer running Bathinda 360, on the same Wi-Fi, e.g. http://192.168.1.20:8080">
            <Input id="server" inputMode="url" autoCapitalize="none" autoCorrect="off" value={value} onChange={(e) => { setValue(e.target.value); setResult(null); }} placeholder="http://192.168.1.20:8080" />
          </Field>
        </div>
        {result && (
          <Callout tone={result.ok ? "info" : "warning"} icon={result.ok ? CheckCircle2 : WifiOff} className="mt-4">{result.message}</Callout>
        )}
        <Button className="mt-4 w-full" size="lg" loading={busy} onClick={save}>Test and save</Button>
      </Card>
      <p className="mt-4 text-xs text-slate-500">Demo builds use plain http on a local network. A real deployment must use an https:// address.</p>
    </div>
  );
}
