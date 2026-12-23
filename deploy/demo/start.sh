#!/usr/bin/env bash
# Arranca la demo dentro de su contenedor: PostgreSQL, Redis, archivos (S3), core-api, broker y web.
# Los datos viven en /data. Si un proceso se cae, el contenedor termina y Docker lo vuelve a arrancar.
set -euo pipefail
: "${PUBLIC_URL:?Falta PUBLIC_URL}" "${JWT_SECRET:?}" "${INTERNAL_SECRET:?}" "${AI_CREDENTIALS_KEY:?}" "${S3_SECRET_KEY:?}"
PG=/usr/lib/postgresql/16/bin
as_pg() { setpriv --reuid=postgres --regid=postgres --init-groups "$@"; }

mkdir -p /data/s3 /data/redis
if [ ! -f /data/pg/PG_VERSION ]; then
  rm -rf /data/pg; install -d -o postgres -g postgres -m 700 /data/pg
  as_pg $PG/initdb -D /data/pg -E UTF8 --locale=C.UTF-8 --auth=trust >/dev/null
fi
rm -f /data/pg/postmaster.pid   # queda si la PC se apagó de golpe
as_pg $PG/postgres -D /data/pg -c listen_addresses=127.0.0.1 -c shared_buffers=64MB -c max_connections=60 &
redis-server --bind 127.0.0.1 --dir /data/redis --appendonly yes --loglevel warning &

export S3_ACCESS_KEY=salon-demo S3_BUCKET=salon-fotos
AWS_ACCESS_KEY_ID=$S3_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$S3_SECRET_KEY \
  weed -logtostderr=true mini -dir=/data/s3 -bucket=$S3_BUCKET >/tmp/weed.log 2>&1 &

for _ in $(seq 120); do as_pg $PG/pg_isready -q -h 127.0.0.1 && break; sleep 0.25; done
psql() { as_pg $PG/psql -h 127.0.0.1 -v ON_ERROR_STOP=1 -qtA "$@"; }
[ "$(psql -c "select 1 from pg_roles where rolname='salon'")" = 1 ] || psql -c "create role salon superuser login"
[ "$(psql -c "select 1 from pg_database where datname='salon'")" = 1 ] || psql -c "create database salon owner salon"

# MrM 22/12/2026: todo en simulación. APP_ENV=development es lo que el sistema exige para encender el simulador.
export APP_ENV=development WHATSAPP_SIMULATOR=1 COOKIE_SECURE=1 TRUSTED_PROXIES=127.0.0.1
export WEB_PUBLIC_URL="$PUBLIC_URL" CORS_ORIGINS="$PUBLIC_URL"
export DATABASE_URL=postgresql+psycopg://salon@127.0.0.1:5432/salon
export FEATURES_DISABLED=CROQUIS_2D,CHECKIN_QR   # Fase 4: todavía no existen

(cd /app/services/core-api && REDIS_URL=redis://127.0.0.1:6379/0 WHATSAPP_BROKER_URL=http://127.0.0.1:8003 \
  exec /opt/core/bin/python /app/deploy/demo/demo_api.py) &
for _ in $(seq 240); do (exec 3<>/dev/tcp/127.0.0.1/8000) 2>/dev/null && break; sleep 0.25; done
# Con OLLAMA_URL el bot usa el modelo local (P-40); sin él, contesta con el modelo falso de las pruebas
[ -n "${OLLAMA_URL:-}" ] || { unset OLLAMA_URL; export E2E_FAKE_LLM=1; }
(cd /app/services/whatsapp-broker && REDIS_URL=redis://127.0.0.1:6379/1 CORE_API_INTERNAL_URL=http://127.0.0.1:8000 \
  exec /opt/broker/bin/uvicorn app.main:app --host 127.0.0.1 --port 8003) &
(cd /app/apps/web && exec node node_modules/next/dist/bin/next start -p 3000 -H 127.0.0.1) &
node /app/deploy/demo/gate.mjs &

wait -n
echo "Un proceso de la demo terminó; se apaga el contenedor" >&2
exit 1
