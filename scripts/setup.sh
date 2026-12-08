#!/usr/bin/env bash
# Deja el repo listo para desarrollar y probar, desde un clon limpio, sin pasos a mano. Idempotente: correrlo de
# nuevo solo repara lo que falte. Funciona en Linux (VM de Claude, CI), macOS y Windows con Git Bash + Docker Desktop.
#   1. .env a partir de .env.example, con secretos de desarrollo generados (nunca toca un .env existente).
#   2. Un .venv por servicio con requirements-dev.lock (Python 3.11, como los Dockerfile; scripts/lock.sh lo genera).
#   3. PostgreSQL 16 + PostGIS + pgvector en 127.0.0.1:5433 y Redis en 6379 (scripts/deps.sh).
#   4. apps/web: npm ci y Chromium de Playwright.
# Uso: bash scripts/setup.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$ROOT"

say ".env"
if [ -f .env ]; then
  echo ".env ya existe; no se toca"
else
  python3 -I - .env.example .env <<'PY'
import base64, os, secrets, sys
src, dst = sys.argv[1], sys.argv[2]
generated = {
    "JWT_SECRET": secrets.token_urlsafe(48),
    "INTERNAL_SECRET": secrets.token_urlsafe(48),
    "AI_CREDENTIALS_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),  # llave Fernet
    "REDIS_PASSWORD": secrets.token_urlsafe(24),
    "S3_SECRET_KEY": secrets.token_urlsafe(24),
}
out = []
for line in open(src, encoding="utf-8").read().splitlines():
    key, sep, value = line.partition("=")
    if sep and not key.startswith("#") and not value and key in generated:
        line = f"{key}={generated[key]}"
    out.append(line)
open(dst, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
  echo ".env creado con secretos de desarrollo"
fi

say "Paquetes del sistema"
if command -v apt-get >/dev/null && [ "$(uname -s)" = Linux ]; then
  # WeasyPrint (PDF de la cotización) necesita Pango; son los mismos paquetes que services/core-api/Dockerfile.
  libs="libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core"
  if ! dpkg -s $libs >/dev/null 2>&1; then
    SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
    $SUDO apt-get update -qq && DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y -qq $libs >/dev/null
  fi
  echo "Pango listo"
else
  echo "No es Linux con apt: se asume que Pango (WeasyPrint) ya está instalado"
fi

say "Python"
for svc in $SERVICES; do
  dir="services/$svc"
  if command -v uv >/dev/null; then
    [ -d "$dir/.venv" ] || uv venv -q --python 3.11 "$dir/.venv"
    uv pip install -q --python "$(venv_python "$svc")" -r "$dir/requirements-dev.lock"
  else
    [ -d "$dir/.venv" ] || python3 -m venv "$dir/.venv"
    "$(venv_python "$svc")" -m pip install -q -r "$dir/requirements-dev.lock"
  fi
  echo "$svc: $("$(venv_python "$svc")" --version)"
done

say "PostgreSQL y Redis"
bash scripts/deps.sh up

say "Web"
# npm ci borra node_modules: solo se corre cuando package-lock.json cambió desde la última instalación.
if [ ! -f apps/web/node_modules/.package-lock.json ] || [ apps/web/package-lock.json -nt apps/web/node_modules/.package-lock.json ]; then
  npm ci --prefix apps/web --no-audit --no-fund
fi
# Chromium de Playwright. Si la red bloquea su descarga (VM de Claude), las pruebas usan el Chromium que ya traiga la
# máquina en $PLAYWRIGHT_BROWSERS_PATH (lib.sh: pw_chromium).
pw_flags=""; [ "$(uname -s)" = Linux ] && [ "$(id -u)" = 0 ] && pw_flags="--with-deps"
if ! (cd apps/web && npx playwright install $pw_flags chromium >/dev/null 2>&1); then
  [ -n "$(pw_chromium)" ] || die "No se pudo descargar Chromium de Playwright y la máquina no trae uno."
  echo "Descarga de Chromium bloqueada; se usa $(pw_chromium)"
fi
echo "apps/web listo"

say "Listo. Siguiente: bash scripts/check.sh"
