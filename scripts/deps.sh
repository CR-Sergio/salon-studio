#!/usr/bin/env bash
# Levanta lo que las pruebas necesitan, igual que docker-compose.yml. Idempotente.
#   PostgreSQL 16 + PostGIS + pgvector en 127.0.0.1:5433, usuario salon/salon, bases salon y salon_test.
#   Redis en 127.0.0.1:6379 con la REDIS_PASSWORD del .env.
#   Con Docker, además, el S3 de desarrollo (SeaweedFS) en 127.0.0.1:8333: lo usan las fotos y los pases QR de
#   `check.sh full`. Sin Docker no hay S3 y `full` no aplica; `fast` no lo necesita.
# Con Docker: docker compose up -d --wait db redis storage. Sin Docker: PostgreSQL y Redis de Debian/Ubuntu.
# En claude.ai (CLAUDE_CODE_REMOTE=true) Docker viene instalado y apagado: PostgreSQL y Redis nativos, y Docker solo para el S3.
# SALON_DEPS=native fuerza el camino sin Docker aunque Docker exista (así lo prueba CI).
# Necesita los .venv de setup.sh si la máquina no trae pg_isready ni redis-cli.
# Uso: bash scripts/deps.sh [up|status]
set -euo pipefail
. "$(dirname "$0")/lib.sh"

PG=16
RUNDIR="$ROOT/.verify-run/deps"; mkdir -p "$RUNDIR"   # git-ignorado; datos y log de Redis
as_postgres() { if [ -z "$SUDO" ]; then runuser -u postgres -- "$@"; else sudo -u postgres "$@"; fi; }

native_up() {
  apt_install "postgresql-$PG" "postgresql-$PG-postgis-3" "postgresql-$PG-pgvector" redis-server \
    || die "Sin Docker ni apt-get: arranca Docker Desktop y corre de nuevo."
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
  # El paquete de Ubuntu puede arrancar su propio Redis sin contraseña en 6379 (systemd): se apaga para usar el nuestro.
  [ "$(redis-cli -h 127.0.0.1 -p 6379 ping 2>/dev/null)" = PONG ] && redis-cli -h 127.0.0.1 -p 6379 shutdown nosave >/dev/null 2>&1
  # La contraseña va por stdin (no en la línea de comandos, que se ve en ps).
  printf 'bind 127.0.0.1\nport 6379\nrequirepass %s\ndaemonize yes\ndir %s\nlogfile %s/redis.log\n' \
    "$(redis_password)" "$RUNDIR" "$RUNDIR" | redis-server -
  for _ in $(seq 10); do redis_ready && return; sleep 1; done
  die "Redis no arrancó en 6379 (revisa $RUNDIR/redis.log)"
}

cloud_s3_up() {
  s3_ready && return
  command -v dockerd >/dev/null || return 1
  if ! docker info >/dev/null 2>&1; then
    $SUDO setsid nohup dockerd >"$RUNDIR/dockerd.log" 2>&1 </dev/null &
    for _ in $(seq 20); do docker info >/dev/null 2>&1 && break; sleep 1; done
  fi
  (cd "$ROOT" && timeout 120 docker compose up -d --wait storage)
}

up() {
  local mode="${SALON_DEPS:-auto}" cloud="${CLAUDE_CODE_REMOTE:-}"
  if [ "$mode" != native ] && [ "$cloud" != true ] && docker info >/dev/null 2>&1; then
    (cd "$ROOT" && docker compose up -d --wait db redis storage)
  else
    native_up
    native_redis_up
    if [ "$mode" != native ] && [ "$cloud" = true ]; then
      cloud_s3_up || echo "AVISO: el S3 no arrancó: no habrá fotos, pases QR ni check.sh full ($RUNDIR/dockerd.log)" >&2
    fi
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
