import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ExternalLink, Info } from "lucide-react";
import { Callout, Card, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";

export default function Services() {
  const { t } = useTranslation();
  const links = useQuery({ queryKey: ["public", "links"], queryFn: () => api<{ items: { label: string; url: string; authority: string }[] }>("/public/service-links") });
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 md:px-6">
      <PageHeader eyebrow={t("nav.services")} title={t("landing.existingTitle")} subtitle={t("landing.existingBody")} />
      <Callout icon={Info} className="mb-6" title="Municipal Corporation and BDA are separate authorities">
        Issues in colonies developed and maintained by Bathinda Development Authority (BDA) are handled through BDA's own e-Services.
        Bathinda 360 flags such complaints for redirection rather than routing them to Municipal Corporation staff.
      </Callout>
      <div className="grid gap-4 sm:grid-cols-2">
        {links.data?.items.map((l) => (
          <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer" className="group">
            <Card className="h-full p-5 transition group-hover:border-brand-300 group-hover:shadow-md">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-navy-900">{l.label}</p>
                  <p className="mt-1 text-sm text-slate-500">{l.authority}</p>
                </div>
                <ExternalLink className="size-4 shrink-0 text-slate-400 group-hover:text-brand-600" />
              </div>
              <p className="mt-3 truncate text-xs text-brand-600">{l.url}</p>
            </Card>
          </a>
        ))}
      </div>
      <p className="mt-6 text-xs text-slate-500">Links verified as publicly reachable on 13 Dec 2026. Bathinda 360 has no data connection with these services.</p>
    </div>
  );
}
