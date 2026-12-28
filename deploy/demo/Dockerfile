# Demo privada (docs/DECISIONES.md, "Demo privada con túnel de Cloudflare"): la app completa en una sola imagen, siempre en simulación.
# Contexto: la raíz del repo.  docker build -f deploy/demo/Dockerfile .
# No es la imagen de producción: ahí cada servicio usa su propio Dockerfile (SRS §1.1).
# Detrás de un proxy que rehace el TLS: --secret id=ca,src=<ca.crt> --build-arg APT_HTTPS=1
ARG CA=/etc/ssl/certs/ca-certificates.crt

FROM python:3.11-slim-bookworm AS python
ARG CA
ENV PIP_CERT=$CA PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY services/core-api/requirements.txt /tmp/core.txt
COPY services/whatsapp-broker/requirements.txt /tmp/broker.txt
RUN --mount=type=secret,id=ca,target=$CA,mode=0444 \
    python -m venv /opt/core && /opt/core/bin/pip install -q -r /tmp/core.txt \
 && python -m venv /opt/broker && /opt/broker/bin/pip install -q -r /tmp/broker.txt

FROM node:22-slim AS web
ARG CA
ENV NODE_EXTRA_CA_CERTS=$CA NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_DEMO_SKIP_TOTP=1
WORKDIR /app/apps/web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN --mount=type=secret,id=ca,target=$CA,mode=0444 npm ci --no-audit --no-fund
COPY apps/web ./
RUN --mount=type=secret,id=ca,target=$CA,mode=0444 npm run build && npm prune --omit=dev --no-audit --no-fund && rm -rf .next/cache

# La app de recepción en su versión web, en /recepcion. gate.mjs cambia CLAVE-DE-RECEPCION por la de esta demo al servirla
FROM node:22-slim AS door
ARG CA
ENV NODE_EXTRA_CA_CERTS=$CA EXPO_NO_TELEMETRY=1 EXPO_OFFLINE=1 EXPO_PUBLIC_API_URL=/recepcion-api/CLAVE-DE-RECEPCION
WORKDIR /app/apps/mobile
COPY apps/mobile/package.json apps/mobile/package-lock.json ./
RUN --mount=type=secret,id=ca,target=$CA,mode=0444 npm ci --no-audit --no-fund
COPY apps/mobile ./
RUN node -e 'const f="app.json",c=JSON.parse(fs.readFileSync(f));c.expo.experiments={...c.expo.experiments,baseUrl:"/recepcion"};fs.writeFileSync(f,JSON.stringify(c))' \
 && npx expo export --platform web --output-dir /door

FROM chrislusf/seaweedfs:4.50 AS storage

FROM ubuntu:24.04
ARG CA APT_HTTPS
# PostgreSQL 16 + PostGIS (SRS §4) + pgvector (P-27), Redis y Pango para los PDF
RUN --mount=type=secret,id=ca,target=$CA,mode=0444 \
    if [ -n "$APT_HTTPS" ]; then sed -i 's|http://|https://|' /etc/apt/sources.list.d/ubuntu.sources; fi \
 && apt-get update -q \
 && DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends \
      postgresql-16 postgresql-16-postgis-3 postgresql-16-pgvector redis-server tini tzdata \
      libssl3t64 libffi8 libsqlite3-0 libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* /var/lib/postgresql/16
COPY --from=python /usr/local /usr/local
COPY --from=python /opt /opt
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=storage /usr/bin/weed /usr/local/bin/weed
RUN ldconfig
COPY services/core-api /app/services/core-api
COPY services/whatsapp-broker /app/services/whatsapp-broker
COPY --from=web /app/apps/web /app/apps/web
COPY --from=door /door /app/door
COPY deploy/demo/start.sh deploy/demo/demo_api.py deploy/demo/demo_samples.py deploy/demo/demo_totp.py deploy/demo/gate.mjs /app/deploy/demo/
ENV PYTHONUNBUFFERED=1 NEXT_TELEMETRY_DISABLED=1
EXPOSE 8080
ENTRYPOINT ["tini", "-g", "--", "bash", "/app/deploy/demo/start.sh"]
