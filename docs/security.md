# Security and privacy

This page lists the controls the code implements today. It is **not** a security certification. A real deployment still needs an independent security audit and penetration test; see [deployment.md](deployment.md#before-real-use).

## Authentication and sessions

| Control | Implementation |
|---|---|
| Password storage | bcrypt hashes. Passwords are never logged or returned. |
| Tokens | Short-lived JWT access tokens (30 min by default) and refresh tokens (7 days). Refresh tokens are stored by ID, **rotated** on every use, and **revoked** on sign-out. Reusing a revoked refresh token revokes all of that user's sessions, as a theft signal. |
| Signing secret | `JWT_SECRET` comes from the environment. Outside development the API **refuses to start** if it is missing or shorter than 32 characters. |
| Brute force | 10 attempts per minute per IP on login, OTP and registration. After 5 wrong passwords the account is locked for 15 minutes. |
| Role sign-in pages | Each role signs in on its own page. The server checks the role **after** the password, so a wrong password gives the same generic error whatever the role, and the role check does not reveal which accounts exist. |
| Citizen OTP | Codes are stored only as an HMAC-SHA256 hash keyed by the server secret. Each code expires after 5 minutes, allows 5 attempts, can be used once, and replaces any earlier code. The audit log records only the last 4 digits of the phone number. In demo mode the code is shown on screen and labelled. Without demo mode the endpoint returns 503 until a real SMS gateway exists, so it never pretends to send. |

## Authorisation (RBAC)

- Every endpoint declares the permission it needs, and the API enforces it. Hiding a button in the UI is never the only protection.
- **Data scope** comes on top of permissions:
  - citizens see only their own complaints;
  - field officers see only complaints assigned to them;
  - department heads see their own department;
  - councillors see their own ward;
  - city-wide roles see everything.
- A record outside your scope returns **404** rather than 403, so the response does not confirm it exists.
- **Least privilege:**
  - the Mayor is read-only by default;
  - the Auditor is read-only and cannot see citizen contact details;
  - councillors can add remarks but cannot assign or close, and see "Citizen (name hidden)".
- Permission tests in `apps/api/tests` check each of these rules, including cross-ward and cross-department access.

## Privacy by design

The platform is designed with India's Digital Personal Data Protection Act, 2023 in mind. **A legal review is still required.**

| Principle | How it is applied |
|---|---|
| Data minimisation | Citizens give a name, mobile number and, optionally, an email. Complaints hold location and photos only as far as the problem needs them. |
| Purpose limitation | Personal data is used to resolve the complaint and contact the citizen, nothing else. |
| Restricted visibility | Citizen name and phone are visible only to officials handling that complaint. They are hidden from councillors, auditors, analytics, the AI assistant and the public portal. |
| Photo metadata | Uploaded images are **re-encoded**, which strips EXIF data including GPS, embedded payloads and anything after the image data. |
| Public portal | Aggregates only. Any count below `TRANSPARENCY_MIN_COUNT` (default 3) is hidden to prevent re-identification. |
| AI assistant | It can call only approved aggregate functions, which return no names, phone numbers or free-text complaint bodies. With `LLM_PROVIDER=none` nothing leaves the server. |
| City updates | Only roles with `announcements:publish` can publish, with scope enforced on the server (councillors: own ward; department heads: own department). Public update feeds contain no author IDs or recipient data. Published updates cannot be edited, only withdrawn. |
| Audit | Sign-ins, city updates (published and withdrawn), wrong-page attempts, OTP requests, workflow changes, settings changes and exports are written to `audit_logs` with actor, role, IP address and request ID. |

**Still needed before real use:** a published privacy notice, consent text, a data-retention schedule, a process for data-subject requests, and a decision on where data is hosted.

## AI and the knowledge base

- **What is sent to the AI provider** (only when `LLM_PROVIDER` is set): the question with phone numbers, emails and ID-like numbers removed; approved knowledge passages; and, in the Mayor assistant, aggregate report output. Citizen names, phones and addresses are never in any tool result.
- **Read-only tools.** The model can only call search and the eight analytics reports. Their parameters are validated against fixed values before running; nothing it writes is executed as code or SQL.
- **Approval and audience.** Only APPROVED documents are retrievable; STAFF passages never reach residents or anonymous users. Uploads, approvals, archiving and re-indexing are audit-logged.
- **Prompt injection.** Retrieved text is marked as reference material; injected instructions cannot act because no tool changes data. Citations are checked against the passages actually shown.
- **Uploads.** PDF, DOCX, HTML, Markdown and text only; at most 10 MB and 300 pages; encrypted PDFs refused; scripts stripped from HTML; duplicate content refused.
- **Logging.** `ai_interactions` stores the redacted question, the answer, sources, tool calls, latency, token counts and the user's rating, for quality review by `knowledge:manage` holders.
- **Public endpoint.** `POST /ai/help` is rate-limited (12/minute per client) and can be limited to signed-in users with `AI_HELP_PUBLIC=false`.

## Input, uploads and output

- All request bodies and query parameters are validated with Pydantic, including types, lengths, patterns and enumerations.
- All database access goes through SQLAlchemy with bound parameters. No SQL is built from user or model text.
- Uploads:
  - only the MIME types in `UPLOAD_ALLOWED_MIME` (JPEG, PNG, WebP) are accepted;
  - the size limit is `UPLOAD_MAX_BYTES` (5 MB by default);
  - the content must actually decode as an image;
  - images larger than 40 megapixels are rejected (decompression-bomb guard);
  - files are re-encoded and stored outside the web root;
  - they are served only through a permission-checked endpoint.
- Errors use a fixed JSON format. Stack traces and internal messages are never sent to clients, and each error carries a request ID for support.

## Transport and browser

- CORS allows only the origins in `CORS_ORIGINS`, with no credentialed cross-origin requests.
- The nginx web image sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy` and `Permissions-Policy`, and hides the server version.
- **TLS (HTTPS) must be terminated in front of the web container in any real deployment.** The demo runs on plain HTTP on localhost only.

## Secrets

- No secret is in source code. `.env` is git-ignored, and `.env.example` contains no real values.
- Webhook secrets are read from the environment variables named in each source's settings, never from the database.
- The demo accounts listed in the README exist only when the **demo seed** is run. Never run the demo seed on a real deployment.

## WhatsApp channel

- **Who is who** is decided by the sender's phone number. Every action then goes through the same services and permission checks as the web app (for example only the complainant or the ward councillor can confirm work; only the assigned officer can start or finish a job).
- **Consent:** an unknown number is told what is stored and why, and must agree before an account is created (consent version and time are recorded). STOP turns WhatsApp off; opt-in and opt-out are audit-logged.
- **Webhook:** accepted only in cloud mode and only with a valid `X-Hub-Signature-256` (HMAC-SHA256 with the app secret). Retries of the same message are processed once. Photos are re-encoded like any upload.
- **Personal data:** the citizen's name and phone go only to the officer assigned to their job. Councillor reports contain ward aggregates only.
- **Demo mode** never contacts WhatsApp. The simulator is limited to the Commissioner and Super Admin, works only in demo mode, and every simulated message is audit-logged.

## Known limitations

- No multi-factor authentication for staff yet. It is recommended before real use.
- The rate limit is stored in memory unless `REDIS_URL` is set. With more than one API instance, use Redis.
- No malware scanning of uploads, beyond the re-encoding step.
- No automated dependency-vulnerability scanning is configured in CI.
