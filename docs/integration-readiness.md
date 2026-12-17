# Integration readiness matrix

**Bathinda 360 is not connected to any government system.** Every connection to an existing portal is a **mock adapter** that produces clearly labelled synthetic records, so the import and de-duplication pipeline can be demonstrated. No integration may be described as live until it has been tested with authorised credentials.

## Status key

| Status | Meaning |
|---|---|
| **Working** | Implemented and tested end to end in this codebase |
| **Mock** | The adapter returns synthetic records labelled *simulated*. The pipeline is real; the source is not. |
| **Link-out** | Citizens are sent to the official service; no data is exchanged |
| **Not connected** | Placeholder only; no adapter logic |
| **Blocked** | Needs something from outside the project (authorisation, API, provider) |

## External systems

| Source (`code`) | Authority | Adapter | Status | What works today | Needed to go live |
|---|---|---|---|---|---|
| MC Bathinda e-Services: complaints (`mc_eservices`) | Municipal Corporation Bathinda | MOCK | **Mock** · Blocked | Simulated sync creates labelled synthetic complaints, de-duplicated on re-run; citizens are linked to the official complaint pages | Written authorisation from MC Bathinda; API or export specification; test credentials; data-sharing agreement |
| Punjab mSeva (`mseva`) | Department of Local Government, Punjab | MOCK | **Mock** · Blocked | As above. mSeva capabilities are **unverified** (the site needs JavaScript; see [existing-services.md](existing-services.md)). | Confirm modules and Bathinda coverage; Department of LG authorisation; API access |
| Punjab Digital MC House, Bathinda (`digital_mc_house`) | MC Bathinda / LG Punjab (NIC) | MANUAL | **Not connected** | Link-out to councillor directory, tenders and RTI | Decide whether any data exchange is needed (for example, an official councillor list); NIC coordination |
| BDA e-Services (`bda_eservices`) | Bathinda Development Authority (**separate from the MC**) | MOCK | **Mock** · Blocked | BDA-area complaints are tagged with authority `BDA` for referral; link-out to BDA e-services | BDA authorisation and a referral or API process |
| CSV import (`csv_import`) | Any authorised data owner | CSV | **Working** | Upload a CSV; rows are validated, imported, and de-duplicated by external ID with change detection; per-row errors are reported | Data supplied in the template format (`GET /integrations/csv-template`) |
| Inbound webhook (`field_webhook`) | Partner systems | WEBHOOK | **Working** | Signed requests (`X-B360-Signature`, HMAC-SHA256) create or update records; unsigned or wrongly signed requests are rejected | A partner system and a shared secret set in `WEBHOOK_SECRET_FIELD` |

## Other external dependencies

| Capability | Setting | Status | Notes |
|---|---|---|---|
| In-app notifications | — | **Working** | Created on every workflow event |
| Email | `EMAIL_ADAPTER` | **Blocked** (disabled) | Recorded as `NOT_SENT_ADAPTER_DISABLED`; needs an SMTP or email provider |
| SMS | `SMS_ADAPTER` | **Blocked** (disabled) | Needs an approved gateway and DLT-registered templates |
| WhatsApp | `WHATSAPP_MODE` | **Built, demo only.** Conversation bot, job cards, confirmations, ward reports and alerts work end to end in the in-app simulator. The Meta Cloud API client, webhook (signature-checked) and template fallback are implemented but **not tested with live credentials**. | A WhatsApp Business account verified by Meta (ideally in the Corporation's name), a dedicated phone number, an access token, the app secret, approved message templates (updates, job cards, confirmation requests, monthly ward report), a public HTTPS webhook URL, and a review of WhatsApp's business-messaging and data policies. |
| Citizen OTP by SMS | `DEMO_MODE`, `SMS_ADAPTER` | **Demo only** | The code is shown on screen in demo mode; returns 503 otherwise |
| Claude (AI agent, help answers, triage) | `LLM_PROVIDER=anthropic`, `LLM_API_KEY` | **Built, off by default; not yet tested with a live key** | The tool loop, citation checks and fallbacks are tested with a scripted client. Needs an Anthropic API key and a decision on what text may be sent (questions and complaint text are redacted). Without it, everything falls back to rules and extractive answers. |
| Embeddings (semantic search) | `EMBEDDING_PROVIDER` | **Optional** (off by default) | Full-text search works without it. Voyage or an OpenAI-compatible endpoint; re-index after enabling. |
| Vision (photo analysis) | `VISION_PROVIDER` | **Optional** (off by default) | Basic image-quality checks run locally |
| Base map | — | **Working** | OpenStreetMap tiles (public, attribution shown) |
| Official ward boundaries | — | **Blocked** | Demo grid until GIS data is supplied |
| Vehicle GPS | — | **Simulated** | DEMO-labelled simulation; needs a telematics feed |

## How a mock becomes a real adapter

1. Obtain written authorisation and API or export documentation from the data owner.
2. Implement a subclass of `BaseAdapter` in `apps/api/app/integrations/adapters.py` that turns source records into `ExternalComplaint` records. Keep secrets in environment variables named by `secret_env_var`.
3. Test it against the owner's test environment. Record the evidence in `integration_sources.verified_capabilities_note`.
4. Change `adapter_type` and `connection_status` only after successful authorised testing. Until then, the UI keeps showing **Mock** or **Not connected**.

The sync pipeline itself needs no changes. It already logs each run (`sync_jobs`), de-duplicates (`external_record_mappings`) and records errors.
