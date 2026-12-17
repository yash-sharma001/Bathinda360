# Entity-relationship diagram

**Database conventions:**
- Every table uses a UUID primary key and `created_at`/`updated_at` timestamps (UTC, timezone-aware). Foreign keys are indexed.
- Geometry columns use PostGIS with SRID 4326 (WGS 84) and GiST spatial indexes.
- Records created by the demo seed have `is_demo = true`. Analytics report whether demo data is included.

The schema is managed by Alembic: `apps/api/alembic/versions/`.

## Core: identity, wards and complaints

```mermaid
erDiagram
  roles ||--o{ users : "has"
  roles }o--o{ permissions : "role_permissions"
  departments ||--o{ users : "staff of"
  wards ||--o{ users : "councillor / home ward"
  users ||--o| citizen_profiles : "citizen details"
  wards ||--o{ citizen_profiles : ""
  users ||--o{ refresh_tokens : "sessions"

  departments ||--o{ complaint_categories : "handles"
  complaint_categories ||--o{ complaints : ""
  departments ||--o{ complaints : "routed to"
  wards ||--o{ complaints : "located in"
  users ||--o{ complaints : "filed by (citizen)"
  users ||--o{ complaints : "current assignee"
  complaints ||--o{ complaints : "duplicate_of"

  complaints ||--o{ complaint_assignments : ""
  complaints ||--o{ complaint_status_history : "timeline"
  complaints ||--o{ attachments : "photos / evidence"
  complaints ||--o{ comments : "public + internal remarks"
  complaints ||--o| feedback : "citizen rating"
  complaint_categories ||--o{ escalation_rules : ""
  departments ||--o{ escalation_rules : ""

  users ||--o{ notifications : ""
  users ||--o{ audit_logs : "actor"

  roles { uuid id PK  string code UK  string name }
  users { uuid id PK  string email UK  string phone  string password_hash  uuid role_id FK  uuid department_id FK  uuid ward_id FK  bool is_active  bool is_demo }
  wards { uuid id PK  int number UK  string name  string zone  geometry boundary "MULTIPOLYGON"  string boundary_source "DEMO | OFFICIAL"  bool is_demo }
  complaints { uuid id PK  string reference_no UK  string title  text description  string status  string priority  uuid category_id FK  uuid department_id FK  uuid ward_id FK  geometry location "POINT"  timestamptz sla_due_at  int escalation_level  uuid citizen_id FK  uuid current_assignee_id FK  string authority  jsonb ai_suggestion  uuid ai_reviewed_by_id FK  string source  string external_ref  uuid duplicate_of_id FK  timestamptz start_due_at  timestamptz work_started_at  timestamptz confirm_requested_at  timestamptz confirmed_at  uuid confirmed_by_id FK  string confirmation_method  int rework_count  bool routed_automatically  jsonb workflow_flags  bool is_demo }
  complaint_status_history { uuid id PK  uuid complaint_id FK  string from_status  string to_status  uuid changed_by_id FK  text note }
  attachments { uuid id PK  string entity_type  uuid entity_id  uuid complaint_id FK  string kind "CITIZEN_EVIDENCE | RESOLUTION_EVIDENCE | INSPECTION | PROGRESS"  string mime_type  int size_bytes  string stored_path  jsonb ai_analysis }
```

## Operations: sanitation, infrastructure and projects

```mermaid
erDiagram
  wards ||--o{ sanitation_workers : ""
  wards ||--o{ sanitation_vehicles : ""
  sanitation_workers ||--o{ sanitation_vehicles : "driver"
  sanitation_workers ||--o{ worker_attendance : ""
  wards ||--o{ routes : ""
  sanitation_vehicles ||--o{ routes : ""
  routes ||--o{ collection_logs : ""
  sanitation_vehicles ||--o{ collection_logs : ""
  wards ||--o{ collection_logs : ""

  departments ||--o{ infrastructure_assets : ""
  wards ||--o{ infrastructure_assets : ""
  infrastructure_assets ||--o{ infrastructure_issues : "inspections / defects"
  complaints ||--o| infrastructure_issues : "raised from"
  wards ||--o{ infrastructure_issues : ""

  departments ||--o{ municipal_projects : ""
  wards ||--o{ municipal_projects : ""
  municipal_projects ||--o{ project_milestones : "planned vs actual"
  municipal_projects ||--o{ project_updates : "progress + photos"
  municipal_projects ||--o{ project_expenditures : ""

  routes { uuid id PK  string name  uuid ward_id FK  uuid vehicle_id FK  string schedule_days  time shift_start  time shift_end  geometry path "LINESTRING" }
  collection_logs { uuid id PK  uuid route_id FK  uuid vehicle_id FK  uuid ward_id FK  date collection_date  string status "COMPLETED | PARTIAL | MISSED"  int stops_covered  numeric weight_kg }
  infrastructure_assets { uuid id PK  string asset_type  string condition  uuid ward_id FK  geometry geom }
  infrastructure_issues { uuid id PK  uuid asset_id FK  string issue_type  string severity  string status  geometry location "POINT" }
  municipal_projects { uuid id PK  string code UK  string name  uuid department_id FK  uuid ward_id FK  string contractor_name  numeric sanctioned_budget  string status  date planned_end_date  date actual_end_date  int progress_percent  bool is_public  string data_source  bool is_demo }
```

## Platform: integrations, settings and audit

```mermaid
erDiagram
  wards ||--o{ announcements : "ward updates (NULL = city-wide)"
  users ||--o{ announcements : "author"
  announcements ||--o{ notifications : "delivered as (entity_type=announcement)"
  integration_sources ||--o{ sync_jobs : "runs"
  integration_sources ||--o{ external_record_mappings : "maps"
  users ||--o{ sync_jobs : "triggered by"
  users ||--o{ system_settings : "updated by"

  integration_sources { uuid id PK  string code UK  string name  string authority  string adapter_type "MOCK | MANUAL | CSV | WEBHOOK"  string public_url  string connection_status  bool is_enabled  string secret_env_var  text verified_capabilities_note }
  sync_jobs { uuid id PK  uuid source_id FK  string trigger  string status  int records_seen  int records_created  int records_updated  int records_skipped  int records_failed  jsonb errors  bool is_simulated }
  external_record_mappings { uuid id PK  uuid source_id FK  string entity_type  string external_id  uuid entity_id  string checksum }
  audit_logs { uuid id PK  uuid actor_id FK  string actor_role  string action  string entity_type  uuid entity_id  jsonb before  jsonb after  string ip_address  string request_id }
  announcements { uuid id PK  string title  text body  string category  string severity "INFO | ADVISORY | URGENT"  uuid ward_id FK  uuid department_id FK  uuid author_id FK  string issuer_label  string status "PUBLISHED | WITHDRAWN"  timestamptz published_at  timestamptz valid_until  int recipients_count  bool is_demo }
  otp_challenges { uuid id PK  string phone  string code_hash  timestamptz expires_at  int attempts  timestamptz consumed_at  string channel "DEMO | SMS" }
```

## Notes

- **De-duplication of imported records:** `external_record_mappings` has a unique constraint on `(source_id, entity_type, external_id)`. Importing the same record twice updates it (when its checksum changed) instead of creating a second complaint.
- **OTP codes** are stored only as an HMAC-SHA256 hash, keyed by the server secret. Each code expires after 5 minutes, allows at most 5 attempts and can be used once.
- **Refresh tokens** are stored by ID (`jti`) so they can be rotated and revoked. Reusing a revoked token revokes every session of that user.
- **Ward boundaries** have `boundary_source`. Every seeded ward is `DEMO`. Official polygons should be loaded with `OFFICIAL` and their source noted in `boundary_note`.

### Workflow automation columns (migration `d5e92f3c8b61`)

- `departments.auto_assign`, `departments.max_open_per_officer` — per-department auto-assignment switch and officer capacity.
- `users.duty_status` (ON_DUTY / OFF_DUTY / ON_LEAVE), `users.duty_updated_at` — availability for auto-assignment.
- `complaint_assignments.method` (AUTO / MANUAL), `reason`; `assigned_by_id` is null for automatic assignments.
- `complaints`: start-by deadline, work start, confirmation request/confirmation (who and how), rework count, auto-routing flag, and `workflow_flags` (reminder bookkeeping).

### Ward project proposals (migration `e7a4c1d9f2b3`)

- `municipal_projects.approval_status` (PROPOSED / RETURNED / APPROVED / REJECTED; existing projects are APPROVED), `proposed_by_id`, `proposed_at`, `justification`, `estimated_cost`, `decided_by_id`, `decided_at`, `decision_note`. `sanctioned_budget` is set by the Mayor's approval and grows with approved top-ups.
- `project_fund_requests` (project_id FK, kind INITIAL/ADDITIONAL, amount_requested, purpose, status, approved_amount, requested_by_id, decided_by_id, decided_at, decision_note).
- Only APPROVED projects appear in the register, ward dashboards, the AI assistant and the public transparency portal.

### WhatsApp (migration `f8b2c6d1a947`)

- `users.whatsapp_opt_in` — the person agreed to WhatsApp messages (citizens can also opt in from their notification preferences; anyone can send STOP).
- `whatsapp_messages` (phone, user_id FK, direction IN/OUT, kind TEXT/LOCATION/IMAGE/BUTTON/TEMPLATE, body, payload with quick-reply buttons, status RECEIVED / SIMULATED_NOT_SENT / SENT / FAILED, provider_message_id for de-duplicating webhook retries, complaint_id FK, is_demo).
- `whatsapp_sessions` (phone unique, user_id FK, state, data, last_inbound_at) — what the bot is waiting for next, and whether WhatsApp's 24-hour reply window is open.

### Knowledge base and AI log (migration `a91d3e5c7b20`)

- `knowledge_documents` (title, source_type UPLOAD / TEXT / SYSTEM, system_key for built-in sources, source_url, publisher, language, audience PUBLIC / STAFF, status DRAFT / APPROVED / ARCHIVED, file_name, content_sha256 for de-duplication, raw_text, ingest_status, chunk_count, embedding_model, uploaded_by_id / approved_by_id FK users, approved_at, is_demo).
- `knowledge_chunks` (document_id FK, ordinal, heading, text, `tsv` tsvector with a GIN index, optional `embedding` float array): one row per retrievable passage.
- `ai_interactions` (user_id FK nullable, channel ASSISTANT / HELP / WHATSAPP, redacted question, mode ai / rules, model, answer, citations, tool_calls, grounding checks, latency_ms, input/output tokens, helpful, feedback_note).
