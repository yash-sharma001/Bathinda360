# API

- **Base path:** `/api/v1`
- **Interactive documentation (OpenAPI/Swagger):** `http://localhost:8000/api/v1/docs`
- **ReDoc:** `/api/v1/redoc`
- **Machine-readable schema:** `/api/v1/openapi.json`

The generated OpenAPI documentation is the authoritative reference for every request and response schema. This page covers the conventions.

## Authentication

| Step | Endpoint | Notes |
|---|---|---|
| Password sign-in | `POST /auth/login` `{email, password, portal}` | `portal` is the sign-in page's key: `citizen`, `mayor`, `commissioner`, `department`, `field`, `councillor`, `auditor` or `admin`. A correct password on the wrong page returns `403 wrong_portal` with `details.portal`. Without `portal`, any role may sign in (for API clients). |
| Citizen OTP request | `POST /auth/otp/request` `{phone}` | **Demo mode only.** Returns `{sent: false, channel: "DEMO", demo_code}`. Outside demo mode it returns `503 otp_unavailable`, because no SMS gateway is integrated. |
| Citizen OTP verify | `POST /auth/otp/verify` `{phone, code}` | The code is valid for 5 minutes, allows 5 attempts and can be used once. It works for citizen accounts only. |
| Refresh | `POST /auth/refresh` `{refresh_token}` | Rotates the token. Reusing an old refresh token revokes all of that user's sessions. |
| Sign out | `POST /auth/logout` | Revokes the refresh token. |
| Who am I | `GET /auth/me` | Profile, role, permissions, department and ward. |

Send the access token as `Authorization: Bearer <token>`. Access tokens last `ACCESS_TOKEN_MINUTES` (30 by default) and refresh tokens `REFRESH_TOKEN_DAYS` (7 by default).

Rate limits: `RATE_LIMIT_AUTH` (default 10 per minute per IP) applies to login, OTP and registration, and `RATE_LIMIT_DEFAULT` (default 300 per minute) to everything else. After 5 wrong passwords, an account is locked for 15 minutes.

## Errors

Every error has the same shape. Internal details are never returned to the client.

```json
{
  "error": {
    "code": "wrong_portal",
    "message": "This account cannot sign in here. Use the citizen sign-in page.",
    "details": { "portal": "citizen" },
    "request_id": "ae314d6c2f80459f990341229fa247c9"
  }
}
```

| HTTP | `code` | When |
|---|---|---|
| 401 | `unauthorized` | Missing, expired or invalid token; wrong password |
| 403 | `forbidden`, `wrong_portal` | Permission denied; wrong sign-in page |
| 404 | `not_found` | Not found **or outside your scope**. A councillor asking for another ward gets 404, not 403, so the response does not reveal which records exist. |
| 409 | `conflict`, `invalid_transition` | For example, approving a complaint that is not awaiting approval |
| 422 | `validation_error` | Invalid input; `details` lists the fields |
| 429 | `rate_limited` | Too many requests |
| 503 | `otp_unavailable` | OTP requested outside demo mode |

Every response carries an `X-Request-ID` header, which matches the `request_id` in the error and in the audit log.

## Lists, filters and periods

- **Pagination:** `?page=1&page_size=20` (maximum 100). The response is `{items, total, page, page_size}`.
- **Filters:** list endpoints take query filters. For example, `GET /complaints` accepts `status` (including the shorthand `OPEN`), `priority`, `ward_id`, `department_id`, `category_id`, `assignee_id`, `overdue`, `untriaged`, `mine`, `q`, `created_from`/`created_to` and `sort`. Repeat a parameter to pass several values (`?status=OPEN&status=ASSIGNED`).
- **Analytics periods:** `period` is one of `today`, `7d`, `30d`, `90d`, `this_month`, `last_month`, `this_year` or `all`.
- **Provenance:** every analytics response includes a `provenance` block: `period_start`, `period_end`, `generated_at`, `latest_record_at`, `includes_demo_data`, `source` and `notes`. Dashboards show it so that every figure carries its period and freshness.

## Endpoints

| Area | Endpoints |
|---|---|
| **Auth** | `POST /auth/login`, `/auth/otp/request`, `/auth/otp/verify`, `/auth/refresh`, `/auth/logout`, `/auth/register` · `GET`/`PATCH /auth/me` |
| **Complaints** | `GET /complaint-categories` · `POST /complaints/suggest` (AI suggestion before filing) · `POST`/`GET /complaints` · `GET /complaints/{id}` · `GET /complaints/{id}/duplicates` · workflow: `POST /complaints/{id}/triage`, `/assign`, `/start`, `/progress`, `/submit-resolution`, `/review` (send back only), `/confirm` (citizen / ward councillor), `/request-confirmation` (field officer reminder), `/auto-assign`, `/reject`, `/mark-duplicate`, `/feedback`, `/comments`, `/attachments` · `GET /attachments/{id}` |
| **Workflow admin** | `GET`/`POST /admin/departments` · `PATCH /admin/departments/{id}` · `GET`/`POST /admin/complaint-categories` · `PATCH /complaint-categories/{id}` (needs `departments:manage`; SLA fields also with `sla:manage`) · `GET /departments/{id}/officers` (availability board; `?include_inactive=true` for managers) · `POST /departments/{id}/officers` (add a field officer; returns a one-time temporary password) · `PATCH /departments/{id}/officers/{user_id}` (home ward, designation, deactivate/reactivate; department head of that department or city-wide admin) · `PUT /users/{id}/duty` |
| **Ward project proposals** | `POST /projects/proposals` (councillor, own ward) · `PUT /projects/{id}/proposal` (revise after return) · `POST /projects/{id}/decision` (Mayor: APPROVE with `sanctioned_amount` / RETURN / REJECT) · `POST /projects/{id}/fund-requests` · `POST /projects/{id}/fund-requests/{rid}/decision` (Mayor) · `GET /project-approvals` · `GET /projects?approval=APPROVED\|PENDING\|REJECTED\|ALL` |
| **Reference** | `GET /departments`, `/wards`, `/wards/locate?lat&lng` |
| **GIS** (GeoJSON) | `GET /gis/wards`, `/gis/complaints`, `/gis/infrastructure` |
| **Analytics** | `GET /analytics/overview`, `/kpis`, `/wards`, `/departments`, `/trend`, `/overdue`, `/ward-matrix`, `/wards/{id}/scorecard`, `/team-workload`, `/report.csv` · `GET /wards/{id}/services` |
| **Sanitation** | `GET /sanitation/summary`, `/vehicles`, `/routes` · `GET`/`POST /sanitation/collection-logs`, `/sanitation/attendance` |
| **Infrastructure** | `GET /infrastructure/summary`, `/assets` · `GET`/`POST /infrastructure/issues` · `PATCH /infrastructure/issues/{id}` |
| **Projects** | `GET`/`POST /projects` · `GET`/`PATCH /projects/{id}` · `POST /projects/{id}/updates`, `/expenditures` · `PATCH /projects/{id}/milestones/{mid}` |
| **Integrations** | `GET /integrations/sources`, `/jobs`, `/mappings`, `/csv-template` · `POST /integrations/sources/{code}/test`, `/sync` · `POST /integrations/csv-import` · `POST /integrations/webhooks/{code}` (signed) |
| **City updates** | `GET /announcements` (manage) · `POST /announcements` · `POST /announcements/{id}/withdraw` · `GET`/`PUT /notifications/preferences` (citizens) |
| **AI** | `GET /ai/assistant/capabilities` · `POST /ai/assistant` (Mayor assistant: AI agent or keyword rules) · `GET /ai/status` (public: which AI features are live) · `POST /ai/help` (help assistant, RAG; open to the public when `AI_HELP_PUBLIC=true`, 12/minute) · `POST /ai/interactions/{id}/feedback` |
| **Knowledge base** (`knowledge:manage`) | `GET`/`POST /knowledge/documents` (multipart: `file` or `text`, `title`, `publisher`, `audience`, `language`, `source_url`; new documents are DRAFT) · `GET /knowledge/documents/{id}` (with passages) · `PATCH /knowledge/documents/{id}` (`status` APPROVED / ARCHIVED / DRAFT, `audience`) · `POST /knowledge/documents/{id}/reindex` · `POST /knowledge/sync` (built-in sources) · `POST /knowledge/search` (test retrieval) · `POST /knowledge/evaluate` · `GET /ai/interactions` (answer log) |
| **Notifications** | `GET /notifications` (filters `kind=updates|activity`, `channel`, `unread_only`) · `POST /notifications/{id}/read`, `/notifications/read-all` |
| **Admin** | `GET`/`POST /users` · `PATCH /users/{id}` · `GET /roles` · `GET /settings` · `PUT /settings/{key}` · `PATCH /complaint-categories/{id}` · `GET /escalation-rules` · `PATCH /escalation-rules/{id}` · `GET /audit-logs` · `POST /admin/escalations/run` |
| **WhatsApp** | `GET /whatsapp/status` · `GET`/`PUT /me/whatsapp` (personal opt-in) · `GET`/`POST /whatsapp/webhook` (Meta verification and inbound messages; cloud mode only, `X-Hub-Signature-256` required) · `GET /whatsapp/simulator/contacts`, `GET /whatsapp/simulator/messages?phone=`, `POST /whatsapp/simulator/send` (multipart: text, button_id, latitude/longitude or photo), `POST /whatsapp/simulator/reset` (demo mode, `whatsapp:manage`) · `POST /whatsapp/ward-reports/send` (councillor: own ward; `all_wards` needs `whatsapp:manage`) |
| **Public** (no sign-in) | `GET /public/overview`, `/public/projects`, `/public/service-links`, `/public/announcements` (filters `ward_id`, `category`, `severity`, `archive`), `/public/announcements/{id}` |
| **System** | `GET /health` (outside `/api/v1`) |

## Webhook signing

`POST /integrations/webhooks/{code}` accepts a request only when its signature is correct:

```
X-B360-Signature: sha256=<hex HMAC-SHA256 of the raw request body, keyed by the source's secret>
```

The secret is read from the environment variable named in the source's `secret_env_var`; the seeded webhook source uses `WEBHOOK_SECRET_FIELD`. The secret is never stored in the database. Unsigned or wrongly signed requests are rejected and logged.
