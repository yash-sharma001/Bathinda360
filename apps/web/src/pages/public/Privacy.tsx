import { PageHeader, Card } from "@/components/ui";

const SECTIONS: [string, string][] = [
  ["Status of this notice", "Draft privacy notice for a prototype. It must be reviewed by the Municipal Corporation's legal team against the Digital Personal Data Protection Act, 2023 and its rules before any real personal data is collected."],
  ["What we collect", "Name, email, optional mobile number, optional ward, complaint text, location you choose to pin, and photos you upload. Photo location metadata (EXIF/GPS) is removed on upload."],
  ["Why", "Solely to register, route, resolve and follow up on your civic complaint, and to produce aggregate service-performance statistics."],
  ["Who can see it", "Your contact details are visible only to the department officials and field officer handling your complaint, and to platform administrators. The Mayor's dashboard, auditors, the public portal and the AI assistant receive aggregates or complaint references only — never your contact details."],
  ["AI processing", "When an external AI provider is configured, only the complaint title and description are sent, after automatic removal of phone numbers, emails and ID numbers. With no provider configured (the default), all classification runs locally."],
  ["Your choices", "Consent is recorded with a version and timestamp at registration. Requests for access, correction or erasure would be handled by the designated grievance officer of the data fiduciary (to be appointed)."],
  ["Security", "Passwords are hashed with bcrypt, access is role-based and enforced on the server, all significant actions are written to an audit log, and uploads are validated and re-encoded."],
];

export default function Privacy() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 md:px-6">
      <PageHeader eyebrow="Privacy" title="Privacy notice (draft)" subtitle="Bathinda 360 prototype — privacy by design." />
      <Card className="divide-y divide-slate-100">
        {SECTIONS.map(([h, b]) => (
          <section key={h} className="p-5">
            <h2 className="font-semibold text-navy-900">{h}</h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{b}</p>
          </section>
        ))}
      </Card>
    </div>
  );
}
