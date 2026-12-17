# Architecture

Bathinda 360 is a monorepo with three parts:

- a React single-page app;
- a FastAPI REST API;
- a PostgreSQL/PostGIS database.

A small background worker handles SLA escalation. Everything runs in Docker Compose.

## System diagram

```mermaid
flowchart LR
  subgraph Users
    C[Citizen<br/>browser / phone]
    S[Staff<br/>Mayor · Commissioner · Dept Head<br/>Field Officer · Councillor · Auditor · Admin]
    P[Public<br/>transparency portal]
  end

  subgraph Web["web (nginx)"]
    SPA[React SPA<br/>Vite build]
  end

  subgraph API["api (FastAPI)"]
    AUTH[Auth & RBAC<br/>JWT · portals · OTP]
    CMP[Complaint workflow]
    AN[Analytics<br/>approved read-only queries]
    AI[AI layer<br/>rules ⟶ optional LLM/vision]
    OPS[Sanitation · Infrastructure · Projects]
    INT[Integration Hub<br/>CSV · webhook · mock portals]
    NOTI[Notifications<br/>in-app · email/SMS/WhatsApp adapters]
    AUD[Audit log]
  end

  W[worker<br/>SLA escalation]
  DB[(PostgreSQL 16<br/>+ PostGIS)]
  FS[(Uploads volume<br/>re-encoded images)]
  LLM[[LLM / vision provider<br/>optional, off by default]]
  GOV[[Government portals<br/>MC e-Services · mSeva · BDA<br/>NOT connected — mock]]

  C & S & P --> SPA
  SPA -- "/api/v1 (JSON, Bearer JWT)" --> API
  API --> DB
  CMP --> FS
  W --> DB
  AI -. "only if LLM_PROVIDER set" .-> LLM
  INT -. "adapter stubs only" .-> GOV
```

## Components

| Component | Technology | Responsibility |
|---|---|---|
| **web** | React 19, TypeScript, Vite, Tailwind CSS v4, Radix UI, TanStack Query, React Hook Form + Zod, Recharts, react-leaflet, i18next | Every screen: public site, citizen app, a dashboard per role, maps and charts. In production, nginx serves the build and forwards `/api` to the API. |
| **api** | FastAPI, Pydantic v2, SQLAlchemy 2, GeoAlchemy2, Alembic, PyJWT, bcrypt, slowapi, Pillow | REST API under `/api/v1`, with permission checks on every endpoint, validation, rate limiting, uploads, analytics and the audit trail. |
| **worker** | Same image as the API | Checks complaints against their SLA every `ESCALATION_INTERVAL_SECONDS`, escalates according to the rules, and notifies the people concerned. |
| **db** | PostgreSQL 16 + PostGIS 3.4 | All records. Geometry is stored for complaint points, ward polygons, routes and assets. |
| **redis** *(optional)* | Redis 7 | Shared rate-limit storage when the API runs as more than one instance. |

## Complaint lifecycle

```mermaid
stateDiagram-v2
  [*] --> SUBMITTED: citizen files (ward from map pin)
  SUBMITTED --> SUBMITTED: routed automatically (citizen chose category) or by official triage
  SUBMITTED --> ASSIGNED: auto-assigned to available officer (or manual)
  SUBMITTED --> REJECTED: not a municipal matter / duplicate
  ASSIGNED --> IN_PROGRESS: field officer starts work
  IN_PROGRESS --> PENDING_APPROVAL: work marked done (after-work photo mandatory)
  PENDING_APPROVAL --> CLOSED: citizen confirms it is fixed
  PENDING_APPROVAL --> RESOLVED: ward councillor confirms (commissioner only if the ward has no councillor)
  PENDING_APPROVAL --> IN_PROGRESS: "not fixed" or sent back by dept head - same officer, new proof needed
  RESOLVED --> CLOSED: citizen rates the service / auto-close after 7 days
  RESOLVED --> REOPENED: citizen not satisfied
  REOPENED --> ASSIGNED
  CLOSED --> [*]
  REJECTED --> [*]
```

- Every change writes a row to `complaint_status_history` and `audit_logs`, and notifies the people concerned.

### Workflow automation (`app/services/workflow.py`)

| Step | Rule |
|---|---|
| Routing | If the citizen picked a category, the complaint goes straight to that category's department. Otherwise it waits for an official to review the (advisory) AI suggestion. |
| Auto-assignment | Among the department's active field officers who are **on duty** and below the department's **max open jobs**: prefer an officer whose home ward is the complaint's ward, then the lightest open workload, then whoever was assigned least recently. The reason is stored on the assignment. If no one qualifies, the complaint waits, the head is alerted once, and it is assigned as soon as an officer comes on duty or frees up. Departments can switch auto-assignment off. |
| Deadlines | Start-by = assignment + 25 % of the category deadline (2 h - 24 h). Resolve-by = the category SLA. |
| Start reminder | Missed start-by: officer and head reminded once; after a second window the job is reassigned once to another available officer. |
| Proof | "Mark work done" requires an after-work photo uploaded since work started (or since the last rework). |
| Confirmation | The citizen or the ward councillor confirms. Department heads can only send work back. Reminders every 24 h (max 3), then the head and Commissioner are alerted. Work is **never** closed automatically while awaiting confirmation. |
| Duty status | On duty / off duty (officer or head) / on leave (head). Going off duty or on leave returns not-started jobs to the queue for reassignment; started jobs stay and the head is told. |

The scheduled run (worker, every 5 minutes) performs the assignment retries, reminders and reassignments alongside SLA escalation.
- Each category has an SLA in hours, which sets the complaint's due time. The worker escalates overdue complaints: level 1 goes to the department head, level 2 to the Commissioner after 24 hours.
- AI suggestions are stored on the complaint as *suggestions*. They take effect only after an official confirms or corrects them, and the reviewer and time are recorded.

## Roles and data scope

Permissions are enforced by the API. The UI hides what a role cannot use, but the server is what blocks it.

| Role | Sign-in page | Sees | Can change |
|---|---|---|---|
| Citizen | `/login/citizen` | Their own complaints | File complaints, add comments and photos, rate, reopen |
| Mayor | `/login/mayor` | City-wide analytics, wards, projects, map, AI assistant | **Read-only oversight** of operations; may publish city updates |
| Municipal Commissioner | `/login/commissioner` | Everything operational | Triage, assign, send back, manage departments & categories, confirm completion only where a ward has no councillor, settings, integrations, city updates |
| Mayor (project approvals) | `/login/mayor` | — | The one operational decision the Mayor takes: approve/return/reject ward project proposals and sanction funds (`projects:approve`). Not given to the Super Admin or Commissioner. |
| Department Head | `/login/department` | Their department's complaints and assets | Triage, assign, set officer duty/leave, send work back for rework (cannot mark it done); publish updates under the department |
| Field Officer | `/login/field` | Complaints assigned to them | Start work, add progress and evidence, submit a resolution |
| Ward Councillor (MC) | `/login/councillor` | **Their own ward only**: complaints, sanitation, infrastructure, projects | Add remarks on complaints in their ward; publish updates to their own ward only; no assigning or closing; citizen identity is hidden |
| Auditor | `/login/auditor` | Performance records, audit trail, integration status | Nothing (read-only); no citizen contact data |
| Super Admin | `/login/admin` | Users, roles, settings, audit | User and system administration |

Sign-in is checked twice. The password is verified first. Then, if the account's role does not belong to the sign-in page it was used on, the API returns `403 wrong_portal` and names the right page. A wrong password always gives the same generic `401`, so the role check does not reveal which accounts exist.

## AI design

```mermaid
flowchart TD
  T[Complaint text + photo] --> R[Rule-based classifier<br/>keywords · categories · priority]
  R --> |LLM_PROVIDER=none| SUG[Suggestion]
  R --> |provider configured| L[LLM refinement<br/>JSON schema, validated]
  L --> |invalid / timeout / error| SUG
  L --> SUG
  SUG --> H[Official confirms or corrects]

  Q[Mayor's question] --> PL[Planner<br/>keywords, or LLM picks a tool]
  PL --> F{{8 approved analytics functions<br/>parameterised, read-only}}
  F --> A[Answer + figures + filters + period + limitations]
```

- The classifier always runs and always gives an answer, so the system works fully offline.

### Retrieval-augmented answers (RAG) and the AI agent

```mermaid
flowchart LR
  subgraph Ingest
    U[Upload: PDF · DOCX · HTML · MD · text] --> X[Extract + normalise]
    SYS[Built-in sources<br/>service links · app guide · deadlines<br/>departments · city updates] --> X
    X --> C[Heading-aware chunks<br/>~900 chars, 150 overlap]
    C --> IDX[(knowledge_chunks<br/>tsvector english+simple<br/>optional embedding)]
  end
  subgraph Answer
    Q2[Question] --> PII[Redact phone / email / ID]
    PII --> RET[Hybrid retrieval<br/>full-text rank + cosine<br/>reciprocal rank fusion]
    IDX --> RET
    RET --> LLM2{Claude configured?}
    LLM2 -- yes --> AG[Claude tool loop<br/>search_knowledge + 8 reports]
    AG --> CHK[Check citations against passages seen<br/>flag numbers not in report output]
    LLM2 -- no / error --> EXT[Extractive answer<br/>best sentences + sources]
    CHK --> OUT[Answer + sources + trace]
    EXT --> OUT
    OUT --> LOG[(ai_interactions<br/>redacted question, sources,<br/>latency, tokens, rating)]
  end
```

- **Approval gate.** Uploaded documents are DRAFT until someone with `knowledge:manage` approves them. Drafts are indexed for preview but never retrieved. Built-in sources are approved automatically and re-indexed only when their content hash changes (on seed, every worker cycle, or "Sync").
- **Audience.** Passages are PUBLIC or STAFF. Residents and anonymous users only ever retrieve PUBLIC passages.
- **Agent loop** (`app/ai/llm.py`). A manual Claude tool-use loop: adaptive thinking, effort from `LLM_EFFORT`, server-side refusal fallback, at most 6 steps (3 for help), and tools withdrawn on the last step so the model must answer. Every tool input is validated before it runs; invalid parameters return an error to the model and are never executed. All tools are read-only.
- **Grounding checks** (`app/ai/grounding.py`). Passages are numbered S1, S2… as they are shown to the model; citations to anything else are removed and recorded. In the Mayor assistant, any number in the answer that does not appear in the report output is listed as "check against the tables".
- **Prompt injection.** Retrieved text is wrapped in `<passage>` tags and the system prompt treats it as reference material, not instructions. No tool can change data, so an injected instruction cannot act.
- **Evaluation** (`python -m app.rag.evaluate`, or Knowledge base → Retrieval quality). Twelve typical questions with expected source documents; reports hit@1, hit@3 and MRR. Full-text baseline on the demo data: hit@3 = 1.00, MRR = 0.88.
- The assistant cannot write SQL. It can only call one of the fixed functions, such as ward ranking, overdue by department or period comparison, with validated parameters. Those functions return aggregates only, never names or phone numbers.

## Integration design

Each external system is an `IntegrationSource` with an adapter type: **MOCK**, **MANUAL**, **CSV** or **WEBHOOK**.

- An adapter outputs normalised `ExternalComplaint` records.
- The sync service de-duplicates them using `external_record_mappings`, which is unique on (source, entity type, external ID). A checksum detects records that changed.
- Every run is logged as a `sync_jobs` row with counts and errors.

See [integration-readiness.md](integration-readiness.md).
