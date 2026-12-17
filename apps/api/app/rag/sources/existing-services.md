# Existing Digital Services — Bathinda (Research Notes)

> Research date: 2026-12-13. Method: read publicly accessible pages only. No logins, no form submissions, no scraping of protected data.
> Anything not directly read is marked **UNVERIFIED**. This document must be re-checked before any official engagement.

Bathinda 360 is an **independent, proposed** civic technology initiative. It is not an officially approved government platform. Its purpose is to add an intelligence and operations layer **alongside** existing services — not to replace them.

## 1. Municipal Corporation Bathinda — mcbathinda.com

Pages read: home, HelpLine, MobileApps, `eservices.mcbathinda.com/Complaints.aspx`, one DepartmentServices page.

| Capability | Observed | Bathinda 360 approach |
|---|---|---|
| Online complaint submission & tracking | **Yes** — `eservices.mcbathinda.com/AddComplaint.aspx` and `Complaints.aspx` (Add / Track) | Do **not** claim MC lacks a complaint system. Bathinda 360 offers its own intake for the demo, and an Integration Hub adapter (`mc_eservices`, MOCK) to ingest/link records once authorised. Citizens are shown a link to the official system. |
| Toll-free complaint helpline | Yes — listed publicly | Shown as an official channel in Citizen Connect |
| Online payments | Linked at `eservices.mcbathinda.com` (not opened) | Link-out only |
| Property tax info / calculator / area rates | Yes (DepartmentServices S=8, PropTaxCalculator, AreaSearch) | Link-out only — no tax features in Bathinda 360 |
| Water/sewerage | Department page exists; bill-payment page not found | Link-out; infrastructure issues tracked as complaints |
| Birth & death, building plans, trade licence | Pages linked (mostly UNVERIFIED) | Link-out only |
| GIS property survey lookup | Yes — `newgis.mcbathinda.com/PropertyDetail.aspx` | Not duplicated. Possible future GIS layer **if** authorised data is shared |
| Ward boundary map viewer | **Not found** on pages read | Gap candidate (UNVERIFIED that none exists elsewhere). Bathinda 360 uses **DEMO** polygons only |
| Mobile apps | Page says "Under Construction" | — |
| Public APIs | **None found** | All adapters are MOCK until official API access is granted |
| Published complaint statistics / SLA dashboard | **Not found** on pages read | Gap candidate → Public Transparency Portal (aggregate only) |

## 2. Punjab mSeva — mseva.lgpunjab.gov.in

The page is rendered by JavaScript. Only the title was retrievable: *"mSeva - Portal for availing Urban Municipal Services Online - Department of Local Government Punjab"*.

- Services offered, complaint (PGR) module, underlying platform, API availability, and Bathinda coverage: **all UNVERIFIED**.
- Assumption (UNVERIFIED): mSeva provides state-wide urban services to Punjab ULBs. Bathinda 360 treats it as an **authoritative transaction system** and links out to it. An `mseva` adapter exists as a **MOCK** stub only.
- A manual browser check is needed before any claim is made about mSeva capabilities.

## 3. Punjab Digital MC House — mcbathinda.punjab.gov.in

Pages read: Home, Tenders, Councillors, About Us.

- Content: about the MC, councillor directory (ward number + profile), utility-service links (external), tenders, RTI, downloadable forms, contact directory. Hosted by NIC Punjab.
- Headline counts shown on the page include 50 councillors and 23 departments — Bathinda 360 does **not** reuse these as data; demo data stays fictional.
- Meeting agendas/resolutions: none visible in the text read.
- Tenders: 10 entries, all dated 2023 in the text read.
- Ward boundaries / ward-wise works / project register: **not found**.
- Bathinda 360 approach: link to Digital MC House for council and tender information. The Municipal Projects module covers **operational tracking** (milestones, evidence, delays). It is not a tender or council-records system.

## 4. Bathinda Development Authority — bdabathinda.punjab.gov.in

`bdabathinda.in/en/e-services` redirects to `bdabathinda.punjab.gov.in/en/e-services`.

- BDA is a **separate authority** (established 2007 for planned development in and around Bathinda). The exact jurisdiction boundary with MC is **UNVERIFIED**.
- E-services are mostly links to state/PUDA/GMADA systems: e-tendering, e-auctions, e-CLU, e-water bill (PUDA), property details/status, RTI status, single-window status, online payments, colony regularisation, grievance submission/status.
- Bathinda 360 approach: **no** BDA functionality is replicated. Citizen Connect shows a "Service is handled by BDA" panel with links. Complaints recorded in Bathinda 360 carry an `authority` field (MC / BDA / Other) so BDA-area issues are redirected, not silently handled by MC staff.

## 5. Verified vs candidate gaps

| Candidate gap | Evidence | Status |
|---|---|---|
| Public aggregate service-performance dashboard (complaints by ward/department, resolution time) | Not found on MC, Digital MC House pages read | Candidate — UNVERIFIED for mSeva |
| Cross-source operations view joining complaints, sanitation, infrastructure and projects | No such view on public pages | Candidate — internal systems unknown |
| Leadership analytics / natural-language querying | Not observable publicly | Candidate — internal systems unknown |
| Ward-level GIS of issues | No ward map found | Candidate |
| Sanitation fleet / route monitoring | Only a "Tipper Beat Plan" PDF found | Candidate — internal systems unknown |

None of these gaps should be presented to officials as confirmed until they are validated with the Municipal Corporation.
