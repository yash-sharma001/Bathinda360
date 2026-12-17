#!/bin/sh
# Start-up for the single-container Render image.
set -e

echo "Applying database migrations..."
alembic upgrade head

# Loads reference data, and the fictional demo dataset only when the database has no users yet.
echo "Seeding (skipped if data already exists)..."
python -m app.seed.run

# Mayor portrait: kept out of the public repository. Upload it in Render as a Secret File named
# mayor.jpg (or mayor.png / mayor.webp); Render mounts secret files at /etc/secrets.
# Render secret files are pasted as text, so a base64 copy is accepted too (secret file "mayor.b64").
if [ -f /etc/secrets/mayor.b64 ]; then
  mkdir -p /usr/share/nginx/html/brand
  if tr -d " \r\n" < /etc/secrets/mayor.b64 | base64 -d > /usr/share/nginx/html/brand/mayor.jpg 2>/dev/null; then
    echo "Mayor portrait installed from Render secret file (mayor.b64)"
  else
    rm -f /usr/share/nginx/html/brand/mayor.jpg; echo "mayor.b64 is not valid base64; portrait skipped"
  fi
fi
for ext in jpg png webp; do
  if [ -f "/etc/secrets/mayor.$ext" ]; then
    mkdir -p /usr/share/nginx/html/brand
    cp "/etc/secrets/mayor.$ext" "/usr/share/nginx/html/brand/mayor.$ext"
    echo "Mayor portrait installed from Render secret file (mayor.$ext)"
  fi
done

# Optional password gate for the web screens (same script the web image uses).
. /deploy/site-auth.sh

export API_UPSTREAM=http://127.0.0.1:8000
envsubst '${PORT} ${API_UPSTREAM} ${SITE_AUTH_REALM}' \
  < /etc/nginx/templates/default.conf.template > /etc/nginx/conf.d/default.conf

# uvicorn listens only inside the container and trusts forwarded headers only from nginx.
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 &
python -m app.workers.escalation &

# Open the public port only once the API answers, so the first visitors never see a 502.
echo "Waiting for the API..."
python - <<'PY'
import time, urllib.request
for _ in range(180):
    try:
        urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2)
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("API did not start within 3 minutes")
PY

echo "Serving on port ${PORT}"
exec nginx -g 'daemon off;'
