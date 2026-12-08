#!/usr/bin/env bash
# Levanta lo que las pruebas necesitan, igual que docker-compose.yml. Idempotente.
#   PostgreSQL 16 + PostGIS + pgvector en 127.0.0.1:5433, usuario salon/salon, bases salon y salon_test.
#   Redis en 127.0.0.1:6379 con la REDIS_PASSWORD del .env.
#   Con Docker, además, el S3 de desarrollo (SeaweedFS) en 127.0.0.1:8333: lo usan las fotos y los pases QR de
#   `check.sh full`. Sin Docker (VM de Claude) no hay S3 y `full` no aplica; `fast` no lo necesita.
# Con Docker: docker compose up -d --wait db redis storage. Sin Docker: PostgreSQL y Redis de Debian/Ubuntu.
# Uso: bash scripts/deps.sh [up|status]
set -euo pipefail
. "$(dirname "$0")/lib.sh"

SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
PG=16
as_postgres() { if [ -z "$SUDO" ]; then runuser -u postgres -- "$@"; else sudo -u postgres "$@"; fi; }

native_install() {
  command -v apt-get >/dev/null || die "Sin Docker ni apt-get: arranca Docker Desktop y corre de nuevo."
  local pkgs="postgresql-$PG postgresql-$PG-postgis-3 postgresql-$PG-pgvector redis-server"
  if ! dpkg -s $pkgs >/dev/null 2>&1; then
    say "Instalando $pkgs"
    $SUDO apt-get update -qq
    DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y -qq $pkgs >/dev/null
  fi
}

native_up() {
  native_install
  pg_lsclusters -h 2>/dev/null | awk '{print $1, $2}' | grep -qx "$PG salon" \
    || $SUDO pg_createcluster "$PG" salon -p 5433 --encoding UTF8 --locale C.UTF-8 >/dev/null
  $SUDO pg_ctlcluster "$PG" salon start >/dev/null 2>&1 || true
  for _ in $(seq 30); do pg_isready -q -h 127.0.0.1 -p 5433 && break; sleep 1; done
  pg_isready -q -h 127.0.0.1 -p 5433 || die "El cluster nativo no respondió en 5433 (pg_lsclusters)."
  # Mismo usuario que la imagen de Docker: superusuario porque las migraciones crean las extensiones postgis y vector.
  as_postgres psql -q -p 5433 -v ON_ERROR_STOP=1 <<'SQL'
SELECT 'CREATE ROLE salon LOGIN SUPERUSER PASSWORD ''salon''' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'salon')\gexec
SELECT 'CREATE DATABASE salon OWNER salon' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'salon')\gexec
SELECT 'CREATE DATABASE salon_test OWNER salon' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'salon_test')\gexec
SQL
}

native_redis_up() {
  redis_ready && return
  [ -n "$(redis_password)" ] || die "Falta REDIS_PASSWORD en .env (corre bash scripts/setup.sh)"
  redis-server --bind 127.0.0.1 --port 6379 --requirepass "$(redis_password)" --daemonize yes \
    --dir /tmp --logfile /tmp/salon-redis.log >/dev/null
  for _ in $(seq 10); do redis_ready && return; sleep 1; done
}

up() {
  if docker info >/dev/null 2>&1; then
    (cd "$ROOT" && docker compose up -d --wait db redis storage)
  else
    native_up
    native_redis_up
  fi
  status
}

status() {
  db_ready || die "PostgreSQL no responde en 127.0.0.1:5433"
  redis_ready || die "Redis no responde en 127.0.0.1:6379 con la REDIS_PASSWORD del .env"
  echo "PostgreSQL en 127.0.0.1:5433 y Redis en 127.0.0.1:6379: listos"
  s3_ready && echo "S3 en 127.0.0.1:8333: listo" || echo "S3 en 127.0.0.1:8333: no hay (solo lo necesita check.sh full)"
}

case "${1:-up}" in
  up) up ;;
  status) status ;;
  *) die "uso: bash scripts/deps.sh [up|status]" ;;
esac
