# Single-container image for Render's free tier (one web service):
# nginx serves the web app and proxies /api to uvicorn; the SLA escalation worker runs alongside.
# Build context is the repository root (see render.yaml).

# ---- web build ----
FROM node:22-alpine AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/ ./
# Same-origin API: leave VITE_SERVER_ORIGIN unset.
RUN npm run build

# ---- runtime ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=10000 \
    UPLOAD_DIR=/data/uploads

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgeos-c1v5 nginx openssl gettext-base \
    && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled/default

WORKDIR /app
COPY apps/api/requirements.txt ./
RUN pip install -r requirements.txt
COPY apps/api/ ./

COPY apps/web/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY apps/web/nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY apps/web/nginx/05-site-auth.envsh /deploy/site-auth.sh
COPY deploy/render/start.sh /deploy/start.sh
COPY --from=web /web/dist /usr/share/nginx/html

RUN mkdir -p /data/uploads && chmod +x /deploy/start.sh

EXPOSE 10000
CMD ["/deploy/start.sh"]
