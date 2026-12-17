# BATHINDA 360

**One City. One Platform. Smarter Governance.**

Bathinda 360 is a working prototype of a municipal governance platform for Bathinda, Punjab. It connects citizens, ward councillors, departments, field staff and the Mayor's Office around a single complaint and service record. Complaints are routed by ward and category, assigned automatically to an available field officer, fixed with mandatory photo proof, and closed only when the citizen or the ward councillor confirms the work is done. City-wide and ward-wise dashboards are built from the same records.

> **Status: proposal and demonstration.** This is an independent, proposed civic-technology initiative. It is **not** an officially approved government platform.
> - All data in the demo (people, complaints, wards, vehicles, projects, figures) is **fictional** and labelled DEMO DATA.
> - The 50 ward boundaries are a **made-up grid**, not official boundaries.
> - No government system is connected. Those connections are mock adapters until written authorisation and API access are granted.
> - It is **not production-ready.** See [docs/deployment.md](docs/deployment.md#before-real-use).

---

## Contents

- [What works today](#what-works-today)
- [Quick start](#quick-start)
- [Sign-in pages and demo accounts](#sign-in-pages-and-demo-accounts)
- [A five-minute demo](#a-five-minute-demo)
- [Running the tests](#running-the-tests)
- [Project layout](#project-layout)
- [Configuration](#configuration)
- [Documentation](#documentation)

## What works today

| Area | What it does |
|---|---|
| **Citizen Connect** | Report a problem in four steps (describe → photo → pin on the map → review). Track it on a timeline, get in-app notifications, rate the fix, or reopen it. Citizens sign in with a mobile OTP (demo code shown on screen) or email and password. |
| **Ward-wise registration** | Every complaint belongs to one of 50 wards, worked out from the map pin. A ward councillor sees their own ward only. |
| **Complaint Intelligence** | Suggests a category, department, priority and summary, and flags likely duplicates. A deterministic rule-based classifier works offline; an LLM provider is optional. An official must confirm every suggestion. |
| **Municipal Operations** | Department queues, **automatic assignment by availability and workload**, officer duty/leave status, start-by and resolve-by deadlines, internal remarks, **mandatory after-work photo proof**, **completion confirmed by the citizen or ward councillor** (not by the department), rework loop, reminders, SLA escalation and a full audit trail. |
| **Ward project proposals** | A ward councillor proposes a project (cost, executing department, justification, milestone timeline). The **Mayor** approves and sanctions funds (can sanction less), returns it for changes, or rejects it. Once approved, the councillor and the department record progress, milestones and spending; spending cannot exceed the sanction, and additional funds need the Mayor again. The Mayor follows progress on the Mayor's Office dashboard ("Awaiting your approval") and the project pages. |
| **Admin: departments & categories** | Create and edit departments (names in English, Punjabi, Hindi; auto-assign on/off; max jobs per officer) and complaint categories (department, deadline, priority, suggestion keywords). Never deleted, only deactivated. |
| **Role dashboards** | Separate designs for the Mayor, Commissioner, Department Head, Field Officer, Ward Councillor, Auditor and Super Admin. |
| **Ward performance matrix** | All 50 wards side by side, compared with the previous period. Sort, filter, map view and CSV download. |
| **Reports** | A printable performance report (save as PDF from the browser), plus CSV export. |
| **AI Mayor Assistant** | Answers plain-language questions ("Which ward has the most unresolved complaints?"). With Claude connected it works as an **agent**: it calls the **eight approved analytics reports** as tools (several per question if needed), searches the knowledge base for policy questions, and writes a short answer with the tables, sources and a step-by-step trace. Figures it states that are not in the report output are flagged. It never runs model-written SQL. Without a model it falls back to keyword routing. |
| **Knowledge base & RAG** (`/app/knowledge`) | Officials upload PDFs, Word files, web pages or text. They are split into passages, indexed (PostgreSQL full-text, plus semantic vectors if an embedding provider is set) and **only used once approved**. Built-in sources (official service links, how the platform works, complaint deadlines, departments, city updates) stay in sync automatically. Includes a test-search screen, a retrieval-quality check (hit@1, hit@3, MRR) and a log of every AI answer with sources, latency, tokens and user ratings. |
| **Help assistant** (Info Center → Ask a question, the floating **Ask** button, WhatsApp option 6) | Residents ask in English, Punjabi or Hindi; answers come **only from approved passages, with numbered sources**. Citations are checked against the passages the model actually saw. Without a model, it quotes the most relevant sentences instead. Phone numbers and emails are removed from questions before they are sent or stored. |
| **Sanitation** | Vehicles, routes, ward schedules, collection logs, worker attendance and missed pickups. Vehicle GPS is **simulated** and labelled DEMO. |
| **Infrastructure** | Roads, drains, sewerage, streetlights and water assets, plus geo-tagged inspection issues. |
| **Projects** | Project register with milestones, progress updates, expenditure and delay tracking (fictional contractors and budgets). |
| **GIS City Map** | Leaflet/OpenStreetMap with complaint clusters, filters, infrastructure layers and DEMO ward polygons. |
| **Integration Hub** | Real CSV import and signed webhooks, with de-duplication by source ID. Government portals are **mock** adapters. |
| **Bathinda Info Center** (`/info`) | Public page with official city and ward updates (filter by ward and topic, archive of expired updates), emergency and civic helplines, links to official services, and city and ward basics. Active urgent city-wide alerts show as a red bar on every public page. |
| **Notification Center** | One inbox per user (`/citizen/notifications`, `/app/notifications`) for complaint activity and city updates, with tabs, unread filter and mark-all-read. Citizens choose which update topics they follow; urgent safety updates cannot be muted. |
| **Publishing city updates** (`/app/announcements`) | The Mayor's Office, the Commissioner, department heads (under their department) and ward councillors (own ward only) publish updates with a preview and a confirmation step. Residents of the ward, or of the whole city, are notified. Updates cannot be edited, only withdrawn, so the record of what residents were told is kept. |
| **WhatsApp** (`/app/whatsapp`) | Citizens register (with consent), **report a problem** (category, description, shared location or ward number, photo), track complaints, read city updates for their area and get useful links, and **confirm finished work** with Yes / No buttons. The assigned **field officer** gets each new job with the citizen's name, phone, address and a directions link, can start it and mark it done with an after-work photo. **Ward councillors** confirm work and get a **monthly ward report** on the 1st of each month (or on demand). Everyone gets complaint updates on WhatsApp if they opt in, and can send STOP. Runs in **demo mode**: messages appear in the in-app WhatsApp simulator and nothing is sent. Built for Meta's WhatsApp Cloud API but not tested with live credentials. |
| **Mobile app** (`/get-app`) | Installable app (PWA) for Android, iPhone and desktop: home-screen icon, full-screen, bottom tab bar (Home · Updates · Report · Alerts · Me), app shortcuts, works on weak connections. Only public city updates are cached; complaints and personal data are never stored for offline use. |
| **Transparency portal** | Public aggregate figures only. Counts below 3 are hidden and no personal data is shown. |
| **Languages** | English, Punjabi and Hindi. Punjabi and Hindi are machine-assisted and need native-speaker review. |

## Quick start

**Requirements:** Docker Desktop, plus Node.js 20+ to run the frontend in development mode.

```bash
cp .env.example .env            # defaults work for local development

# 1. Database, API and the SLA escalation worker
docker compose up -d db api worker

# 2. Load the fictional demo dataset (wipes data in the dev database)
docker compose exec api python -m app.seed.run --reset

# 3a. Frontend in development mode (hot reload) → http://localhost:5173
cd apps/web && npm install && npm run dev

# 3b. …or the production-style frontend (nginx) → http://localhost:8080
docker compose --profile full up -d --build web
```

| URL | What |
|---|---|
| http://localhost:5173 or http://localhost:8080 | The app |
| http://localhost:8000/api/v1/docs | Interactive API documentation (OpenAPI) |
| http://localhost:8000/health | API health check |

Database migrations run automatically when the API container starts (`alembic upgrade head`).

**Seed options**

```bash
docker compose exec api python -m app.seed.run                   # seed only if the database is empty
docker compose exec api python -m app.seed.run --reset           # DEVELOPMENT ONLY: wipe everything, then seed
docker compose exec api python -m app.seed.run --reference-only  # roles, departments, categories, wards, settings — no demo people
```

## Sign-in pages and demo accounts

Each role has its own sign-in page. The server checks the role: an account used on another role's page is refused, and the error links to the right page. Open **http://localhost:5173/login** to choose a page.

> ⚠️ **Development-only credentials.** These accounts are fictional and created only by the demo seed. Never create them in a real deployment.

| Role | Sign-in page | Email | Password |
|---|---|---|---|
| Citizen | `/login/citizen` | citizen@demo.bathinda360.example (or mobile **9000000001** by OTP) | `Citizen@2026!` |
| Mayor | `/login/mayor` | mayor@demo.bathinda360.example | `Mayor@2026!` |
| Municipal Commissioner | `/login/commissioner` | commissioner@demo.bathinda360.example | `Commissioner@2026!` |
| Department Head (Streetlights) | `/login/department` | head.streetlight@demo.bathinda360.example | `DeptHead@2026!` |
| Department Head (Sanitation) | `/login/department` | head.sanitation@demo.bathinda360.example | `DeptHead@2026!` |
| Field Officer (Streetlights) | `/login/field` | fo.streetlight1@demo.bathinda360.example | `Field@2026!` |
| Ward Councillor (any ward) | `/login/councillor` | councillor.w**NN**@demo.bathinda360.example (NN = 01–50, e.g. `councillor.w06`) | `Councillor@2026!` |
| Auditor | `/login/auditor` | auditor@demo.bathinda360.example | `Auditor@2026!` |
| Super Admin | `/login/admin` | admin@demo.bathinda360.example | `Admin@2026!` |

Every sign-in page also has a **demo accounts** panel with a **Use** button that fills in the login.

**Citizen OTP in demo mode:** no SMS is sent. The six-digit code is shown on screen in a box labelled "DEMO MODE — no SMS was sent". With `DEMO_MODE=false` the OTP request returns *503 otp_unavailable* until an approved SMS gateway is integrated. The app never pretends a code was sent.

**Mayor's photo:** the portrait is loaded from `apps/web/public/brand/mayor.jpg` (`.png` and `.webp` also work). Without it, a "PM" monogram is shown. Use only a photo his office has cleared, and leave the file out of any public repository until then.

## A five-minute demo

1. **Citizen** (`/login/citizen`, OTP with 9000000001): open **Report an issue**, type "streetlight not working near the park", watch the suggestion appear and click **Use suggestion**. Pin a location in Ward 06 and submit. It is routed and assigned to an on-duty officer immediately — see the **Service timeline**.
2. **Ward Councillor — Ward 06** (`/login/councillor`, `councillor.w06`): the new complaint appears on the ward dashboard. The citizen's name and contact details are hidden from the councillor.
3. **Department Head — Streetlights** (`/login/department`): the **Availability & auto-assignment** board shows who is on duty and their load. **Add field officer** creates a staff account (the temporary password is shown once), and the pencil icon changes an officer's home ward or deactivates them. Open the complaint: the assignment history says **Automatic** and why. (Complaints filed without a category wait in **Needs review**.)
4. **Field Officer** (`/login/field`): **My day** (on/off-duty switch) → start work → upload an **after-work photo** → **Mark work done**.
5. **Citizen**: the complaint shows **Is it fixed?** Choose **Yes** (closes it, with a rating) or **No, not fixed** (goes back to the same officer, who must upload new proof). The ward councillor can confirm instead. The demo citizen's complaint **B360-DEMO-CNFM1** is already waiting for confirmation.
6. **WhatsApp** (as the **Commissioner**, sidebar → **WhatsApp**): chat as the demo citizen (*hi* → *1* → category → description → ward *6* → *skip*), then open the assigned field officer's chat to see the job card with the citizen's details and a **Start work** button. Councillor Ward 06's chat has November's ward report. Everything is labelled demo; nothing is sent to WhatsApp.
7. **Info Center** (`/info`, no sign-in): see the urgent alert bar and the city updates. As **Councillor — Ward 06**, open **City updates**, publish a notice, then check the demo citizen's **Notifications**.
8. **Ward project proposal**: as **Councillor — Ward 06**, open **Projects → Propose a project** (or the *Development works* tab of the ward dashboard). As the **Mayor**, approve it from **Awaiting your approval** with a fund sanction. Back as the councillor, add a progress update and an expenditure; the Mayor sees both. The demo data already has proposals in every stage, including a pending top-up request.
9. **Mayor** (`/login/mayor`): the Mayor's Office shows the change. Open **Ward performance**, ask the **AI Assistant** "Compare this month with last month", then **Report (PDF)** → **Save as PDF**.

## Permanent online demo

The repository includes a Render Blueprint (`render.yaml`) for a free, always-same link. Steps and free-tier limits (sleeps when idle; free database deleted after 30 days) are in [docs/deployment.md](docs/deployment.md#permanent-demo-on-render-free-tier).

## Mobile app

Bathinda 360 is an installable web app (PWA). The same code serves the website and the app, and there is no separate store build.

- **Try it on this computer:** open the production build at http://localhost:8080 in Chrome or Edge, then click the install icon in the address bar (or **Menu → Get the app → Install the app**).
- **On a phone:** browsers allow installing only from an **https://** address. Deploy the demo with HTTPS (see [docs/deployment.md](docs/deployment.md)), open it on the phone, then:
  - **Android:** tap **Install the app** on the *Get the app* page, or browser menu → **Install app**;
  - **iPhone:** Safari → **Share** → **Add to Home Screen**.
- The service worker (`apps/web/public/sw.js`) is registered only in production builds. It never caches signed-in API responses.

### Android APK (demo sideload build)

The same web app is packaged as an Android app with Capacitor (`apps/web/android/`, app id `org.bathinda360.demo`). The APK contains the screens only; it talks to a Bathinda 360 server over the network.

- **Get it:** `Bathinda360-demo.apk` in the repository root (a copy of `apps/web/android/app/build/outputs/apk/debug/app-debug.apk`).
- **Server address:** baked in at build time via `VITE_SERVER_ORIGIN` (for example the public HTTPS address of your deployment, or `http://<computer-ip>:8080` on the same Wi-Fi). It can be changed in the app: **Menu → Server settings**. If no address is set, the app asks on first launch.
- **To use it on a phone:**
  1. Start the production stack on this PC: `docker compose --profile full up -d`.
  2. Connect the phone to the **same Wi-Fi**. Windows Firewall must allow inbound TCP 8080 (an admin can run `netsh advfirewall firewall add rule name="Bathinda360 demo" dir=in action=allow protocol=TCP localport=8080 profile=private`).
  3. Copy the APK to the phone, open it, and allow **Install unknown apps** for the file manager or browser when asked.
- **Rebuild:**
  ```powershell
  cd apps/web
  $env:VITE_SERVER_ORIGIN="http://<server-address>:8080"; npx vite build; Remove-Item Env:VITE_SERVER_ORIGIN
  npx cap sync android
  $env:JAVA_HOME="$env:USERPROFILE\android-tools\jdk"; $env:ANDROID_HOME="$env:USERPROFILE\android-tools\sdk"
  cd android; .\gradlew.bat assembleDebug
  ```
  The toolchain (JDK 21, Android SDK platform 37, build-tools 37) was installed under `%USERPROFILE%\android-tools`. Android Studio is not required.
- **Limits:** this is a **debug build** for demos: it is signed with a debug key, talks to the server over plain HTTP on the local network, and cannot be published. A Play Store release needs an HTTPS server, a release signing key kept safe by the Corporation, cleartext traffic switched off, and a Google Play developer account in the Corporation's name. An iPhone app needs a Mac with Xcode and an Apple developer account.

## Running the tests

```bash
# Backend: unit, API, permission, workflow-automation, project-approval, integration-adapter and AI-fallback tests (147 tests, including the RAG pipeline and a scripted Claude client)
docker compose run --rm --no-deps api pytest -q

# Frontend: typecheck and unit/component tests (Vitest)
cd apps/web
npm run typecheck
npm test

# End-to-end browser tests (Playwright) — need the API running with demo data seeded and the dev server on :5173.
# The suite logs in more often than the default 10/minute login limit, so raise it for the run:
RATE_LIMIT_AUTH=200/minute docker compose up -d api
cd apps/web && npx playwright install chromium && npm run test:e2e
docker compose up -d api            # restore the normal limit afterwards
```

The end-to-end tests cover the full automated complaint lifecycle (auto-routing, auto-assignment, proof, "not fixed" rework, councillor confirmation), creating a department and category as an admin, officer availability, a ward project from proposal through Mayor's fund sanction to progress and spending reports, per-role dashboards, per-role sign-in pages (including wrong-page refusal and demo OTP), the WhatsApp simulator (citizen report → officer job card) and WhatsApp opt-in, ward routing to councillors, the ward matrix, publishing a ward update and receiving it in the Notification Center and Info Center, the AI assistant's provenance, asking the help assistant and getting sourced answers, uploading a knowledge document that stays unsearchable until approved, the Integration Hub's "never live" labels, and the phone layout with app installability.

## Project layout

```
.
├── apps/
│   ├── api/                 FastAPI backend
│   │   ├── app/
│   │   │   ├── api/v1/      REST endpoints (auth, complaints, analytics, operations, integrations, ai, public)
│   │   │   ├── core/        config, database, RBAC, security, rate limiting, errors
│   │   │   ├── models/      SQLAlchemy models (PostGIS geometry)
│   │   │   ├── services/    complaint workflow, analytics, escalation, notifications, storage, audit
│   │   │   ├── ai/          rule-based classifier + optional LLM/vision providers
│   │   │   ├── integrations/  adapters (CSV, webhook, manual, mock portals) + sync service
│   │   │   ├── seed/        reference data and the fictional demo dataset
│   │   │   └── workers/     SLA escalation worker
│   │   ├── alembic/         database migrations
│   │   └── tests/           pytest suite
│   └── web/                 React + TypeScript + Vite frontend
│       ├── src/pages/       public, citizen and staff pages (role homes in staff/home)
│       ├── src/components/  UI kit, charts, map, shells
│       ├── src/lib/         API client, auth, portals, brand, i18n, types
│       ├── e2e/             Playwright tests
│       ├── Dockerfile       production image (nginx)
│       └── nginx/           nginx config (SPA + /api proxy + security headers)
├── docs/                    architecture, ER diagram, API, deployment, security, data assumptions, integrations
├── infra/db/init/           creates the test database on first start
├── docker-compose.yml
└── .env.example
```

## Configuration

All settings are environment variables. [.env.example](.env.example) lists each one with a comment. The most important:

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `development` | Outside `development`/`test`, the API refuses to start without a strong `JWT_SECRET`. |
| `DEMO_MODE` | `true` | Shows DEMO DATA banners, simulated GPS and the on-screen demo OTP. |
| `JWT_SECRET` | *(empty)* | **Required** outside development. Never commit it. |
| `CORS_ORIGINS` | localhost dev URLs | Comma-separated list of allowed browser origins. |
| `RATE_LIMIT_AUTH` | `10/minute` | Login, OTP and registration limit per client IP. |
| `LLM_PROVIDER` | `none` | `anthropic` turns on Claude: the AI agent in the Mayor assistant, AI answers in the help assistant, and LLM-refined complaint triage. `openai_compatible` covers triage only. `none` keeps everything offline (rule-based). |
| `LLM_MODEL` / `LLM_API_KEY` | `claude-opus-5-5` / empty | Model and key. Never commit the key; set it in the host's environment settings. |
| `LLM_EFFORT` / `LLM_FALLBACKS` | `medium` / `true` | Claude effort level; server-side refusal fallback on the first-party API. |
| `EMBEDDING_PROVIDER` | `none` | `voyage` or `openai_compatible` adds semantic search next to full-text search (`EMBEDDING_MODEL`, `EMBEDDING_API_KEY`, `EMBEDDING_BASE_URL`). Re-index documents after changing it. |
| `RAG_TOP_K` / `AI_HELP_PUBLIC` | `6` / `true` | Passages given to the help assistant; whether people who are not signed in may use it. |
| `EMAIL_ADAPTER` / `SMS_ADAPTER` | `disabled` | While disabled, notifications are recorded as *not sent*. |
| `WHATSAPP_MODE` | `demo` | `demo`: messages stay in the in-app WhatsApp simulator and are recorded as *simulated, not sent*. `cloud`: Meta WhatsApp Cloud API using `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET` (webhook signatures), `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_UPDATE_TEMPLATE`. `off`: disabled. |
| `PUBLIC_BASE_URL` | empty | Public address used to build links inside WhatsApp messages. |
| `TRANSPARENCY_MIN_COUNT` | `3` | Public figures below this count are hidden. |

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | System diagram, components, complaint lifecycle, role model |
| [docs/er-diagram.md](docs/er-diagram.md) | Entity-relationship diagram and table notes |
| [docs/api.md](docs/api.md) | API conventions, authentication, errors, endpoint list |
| [docs/deployment.md](docs/deployment.md) | Deployment guide and the checklist before real use |
| [docs/security.md](docs/security.md) | Security and privacy controls |
| [docs/data-assumptions.md](docs/data-assumptions.md) | What is fictional, what is assumed, what must come from the Corporation |
| [docs/integration-readiness.md](docs/integration-readiness.md) | Integration readiness matrix |
| [docs/existing-services.md](docs/existing-services.md) | Research notes on existing MC Bathinda, mSeva, Digital MC House and BDA services |
