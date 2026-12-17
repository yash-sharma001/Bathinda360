# Deployment guide

> Bathinda 360 is a **prototype**. The steps below produce a working demonstration server. They do **not** by themselves make the system ready for real citizens. Work through [Before real use](#before-real-use) first.

## 1. Demonstration server (single machine)

Requirements: a Linux VM with 2 vCPU, 4 GB RAM and 20 GB disk, running Docker Engine and the Compose plugin.

```bash
git clone <repository> bathinda360 && cd bathinda360
cp .env.example .env
```

Edit `.env`:

```ini
ENVIRONMENT=staging                 # anything other than development/test enforces a strong secret
DEMO_MODE=true                      # keep true while showing fictional data
JWT_SECRET=<48+ random characters>  # python -c "import secrets;print(secrets.token_urlsafe(48))"
POSTGRES_PASSWORD=<strong password>
CORS_ORIGINS=https://demo.example.org
```

Then start everything:

```bash
docker compose --profile full up -d --build      # db, api, worker, web (nginx on :8080)
docker compose exec api python -m app.seed.run --reset   # fictional demo data — DEMO SERVERS ONLY
curl -f http://localhost:8080/healthz && curl -f http://localhost:8000/health
```

**Development settings in `docker-compose.yml` to change on a server:**
- **API port and reload:** the `api` service mounts the source code and runs with `--reload`. For a server, remove the `./apps/api:/app` volume and the `command:` override, so the image's own command runs (`alembic upgrade head && uvicorn …` without reload). Also stop publishing port 8000: nginx in the `web` container already forwards `/api`.
- **Database port:** remove the `db` port mapping (`5432`) unless you need it.
- **Web port:** `WEB_PORT` sets the published port of the web container (8080 by default).

### HTTPS

Put a TLS-terminating reverse proxy in front of the `web` container, such as Caddy, Traefik, nginx with Let's Encrypt, or a cloud load balancer. Example with Caddy:

```
demo.example.org {
    reverse_proxy localhost:8080
}
```

Only the reverse proxy should be reachable from the internet.

### The web image

`apps/web/Dockerfile` builds the React app and serves it with nginx (`apps/web/nginx/`):

- `/api/*` is forwarded to `API_UPSTREAM` (default `http://api:8000`), so you can point the image at another backend without rebuilding it.
- Every other path is served as the single-page app.
- Hashed assets are cached for a year; `index.html` and `/brand/*` are always revalidated.
- Security headers are added and the server version is hidden.
- `GET /healthz` is the container health check.

```bash
docker build -t bathinda360-web apps/web
docker run -p 8080:80 -e API_UPSTREAM=http://my-api:8000 bathinda360-web
```

## 2. Operations

| Task | Command |
|---|---|
| Apply migrations | Run automatically when the API starts; manually: `docker compose exec api alembic upgrade head` |
| Check migration state | `docker compose exec api alembic current` |
| Back up the database | `docker compose exec -T db pg_dump -U bathinda360 -Fc bathinda360 > backup-$(date +%F).dump` |
| Restore | `docker compose exec -T db pg_restore -U bathinda360 -d bathinda360 --clean < backup.dump` |
| Back up uploads | Copy the `uploads` Docker volume (complaint photos) along with the database |
| Logs | `docker compose logs -f api worker web` |
| Run an escalation pass now | `POST /api/v1/admin/escalations/run` (admin) or restart `worker` |
| Shared rate limits with more than one API instance | `docker compose --profile redis up -d redis` and set `REDIS_URL=redis://redis:6379/0` |

## 3. Turning features on

| Feature | Setting | Requirement |
|---|---|---|
| AI agent, help answers and triage (Claude) | `LLM_PROVIDER=anthropic`, `LLM_API_KEY` (optional `LLM_MODEL`, default `claude-opus-5-5`; `LLM_EFFORT`) | An Anthropic API key and a decision about what text may be sent to the provider. On Render, add these under the web service's **Environment** and save; the site restarts. Then check that **Knowledge base → Answer generation** shows "Claude connected". Rules and extractive answers stay as the fallback. |
| Semantic search | `EMBEDDING_PROVIDER=voyage`, `EMBEDDING_API_KEY` (optional `EMBEDDING_MODEL`, default `voyage-3.5`) | A Voyage AI key, or an OpenAI-compatible embeddings endpoint. Then re-index uploaded documents (`POST /knowledge/documents/{id}/reindex`); built-in sources re-index on their next change. |
| Photo analysis | `VISION_PROVIDER` | As above |
| SMS / email alerts | `SMS_ADAPTER`, `EMAIL_ADAPTER` | An approved provider, DLT-registered SMS templates, and an adapter implementation. Until then, notifications are recorded as *not sent*. |
| WhatsApp | `WHATSAPP_MODE=cloud` plus `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_UPDATE_TEMPLATE`, `PUBLIC_BASE_URL` | A Meta-verified WhatsApp Business account and number, approved templates, and the webhook `https://<host>/api/v1/whatsapp/webhook` registered in the Meta app. Test with a few staff numbers before announcing it to residents. Until then it runs in demo mode (in-app simulator only). |
| Real citizen OTP | `DEMO_MODE=false` plus an SMS adapter | Without an SMS adapter, OTP returns 503 by design |
| Official ward boundaries | Load GeoJSON into `wards.boundary` with `boundary_source='OFFICIAL'` | Boundaries supplied by MC Bathinda or Town Planning |
| Government portal sync | Replace the MOCK adapter | Written authorisation and API documentation. See [integration-readiness.md](integration-readiness.md). |

## Before real use

The prototype must **not** handle real citizens' data until each item below is done and signed off.

**Governance**
- [ ] Formal approval and ownership by the Municipal Corporation Bathinda, with an agreed operating model (who triages, SLA owners, escalation contacts)
- [ ] Hosting decision, ideally government cloud or NIC, with data stored in India
- [ ] Privacy notice, consent text, retention schedule and grievance-officer details, reviewed under the DPDP Act 2023

**Security**
- [ ] Independent security audit and penetration test (CERT-In empanelled auditor)
- [ ] Multi-factor authentication for staff accounts
- [ ] A fresh database with **no demo seed**: create real staff accounts through the admin console, never the demo accounts
- [ ] Secrets in a secret manager, not a file on the server; rotate `JWT_SECRET` and database passwords
- [ ] HTTPS only, HSTS enabled, database and API not reachable from the internet
- [ ] Malware scanning for uploads, and dependency-vulnerability scanning in CI

**Reliability**
- [ ] Automated, tested database and upload backups (with a restore drill)
- [ ] Monitoring and alerting (uptime, errors, queue lag, disk)
- [ ] Load test sized for Bathinda's population and expected complaint volume

**Content and data**
- [ ] Real departments, categories, SLAs and staff lists from the Corporation
- [ ] Official ward boundaries and councillor list
- [ ] Native-speaker review of the Punjabi and Hindi text
- [ ] Training for officers, field staff and councillors


## Showing the demo over the internet

Before the demo is reachable from outside this network:

1. **Set a real `JWT_SECRET` in `.env`** (48+ random bytes). Without it the API falls back to the development secret in the source code, and anyone who has seen the code could forge a sign-in.
2. **Set `SITE_USER` and `SITE_PASSWORD` in `.env`.** nginx then asks for that username and password before showing any screen (`apps/web/nginx/05-site-auth.envsh`). The API under `/api`, the manifest and the app icons stay open: the API has its own sign-in, and the Android app calls it directly. The Mayor's portrait (`/brand/`) is behind the gate.
3. Rebuild: `docker compose --profile full up -d --build`.

Every response carries `X-Robots-Tag: noindex, nofollow`, so search engines do not list the demo.

**Client addresses behind a proxy.** nginx accepts `X-Forwarded-For` only from private addresses (a tunnel or load balancer on the same machine or network) and passes a single client address to the API; uvicorn runs with `--proxy-headers` and trusts only private proxy addresses. The login rate limit and the audit log therefore see each visitor's own address instead of the proxy's. Someone already on the local network could still forge that header to dodge the rate limit; on a real server, restrict `set_real_ip_from` and `--forwarded-allow-ips` to the actual proxy.


## Permanent demo on Render (free tier)

`render.yaml` is a Render Blueprint. It creates one free PostgreSQL database and one free web service built from `deploy/render/Dockerfile`, which runs everything in a single container: nginx serves the web app and forwards `/api` to uvicorn, and the SLA escalation worker runs alongside. On first start the container applies the migrations and loads the fictional demo dataset; later starts skip the data load.

**Mayor portrait on Render.** The photo is not in the repository. In the Render dashboard open the web service, then **Environment → Secret Files → Add Secret File**, name it `mayor.b64` and paste the image as base64 text (Render secret files are text; `base64 -w0 mayor.jpg` produces it). A file named `mayor.jpg` / `.png` / `.webp` also works where Render accepts the raw file. The container copies it into the site on every start; save the change to redeploy.

1. Push this repository to a **private** GitHub repository. `.env` is git-ignored and must never be pushed.
2. In Render: **New → Blueprint**, connect GitHub, pick the repository, and enter a `SITE_PASSWORD` when asked. `JWT_SECRET` is generated by Render.
3. Wait for the first deploy, about 5–10 minutes. The address is shown on the service page, e.g. `https://bathinda360.onrender.com`. It stays the same on every redeploy.

Every push to the connected branch redeploys automatically.

**Free-tier limits (measured locally with the same CPU and memory caps):**
- The service **sleeps after about 15 minutes without visitors**. The next visit wakes it in about 1–1.5 minutes; open the link a few minutes before a demo.
- The first deploy's start-up, including the demo data load, takes about 2.5 minutes. The app uses about 180 MB of the 512 MB memory limit.
- **Render deletes free databases 30 days after creation** unless the database is upgraded to a paid plan. Recreating it reloads the demo data, but anything added during demos is lost.
- There is no persistent disk: complaint photos uploaded during a demo disappear when the service restarts or redeploys.
- The demo accounts and their passwords are the development credentials from the README, so anyone who reaches the API could sign in with them. Keep the site password private, and never put real citizen data on this deployment.
