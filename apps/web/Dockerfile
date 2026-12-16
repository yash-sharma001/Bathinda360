# ---- build ----
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---- serve ----
FROM nginx:1.27-alpine
RUN apk add --no-cache openssl
# The nginx image renders /etc/nginx/templates/*.template with envsubst at start-up,
# so API_UPSTREAM can point at any backend without rebuilding the image.
ENV API_UPSTREAM=http://api:8000 \
    PORT=80
COPY nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --chmod=0755 nginx/05-site-auth.envsh /docker-entrypoint.d/05-site-auth.envsh
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/healthz || exit 1
