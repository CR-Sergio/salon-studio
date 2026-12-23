#!/usr/bin/env bash
# Deja el repo listo para desarrollar y probar, desde un clon limpio, sin pasos a mano. Idempotente: correrlo de
# nuevo solo repara lo que falte. Funciona en Linux (VM de Claude, CI), macOS y Windows con Git Bash + Docker Desktop.
#   1. .env a partir de .env.example, con secretos de desarrollo generados (nunca toca un .env existente).
#   2. Un .venv por servicio con requirements-dev.lock (Python 3.11, como los Dockerfile; scripts/lock.sh lo genera).
#   3. PostgreSQL 16 + PostGIS + pgvector en 127.0.0.1:5433 y Redis en 6379 (scripts/deps.sh).
#   4. apps/web y apps/mobile: npm ci; Chromium de Playwright.
# Uso: bash scripts/setup.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$ROOT"

mkdir -p .verify-run   # git-ignorado: logs de setup y de las instancias locales

say ".env"
if [ -f .env ]; then
  echo ".env ya existe; no se toca"
else
  # node (ya requerido por apps/web) en lugar de python3, que Git Bash en Windows no siempre trae.
  node - .env.example .env <<'JS'
const fs = require("fs"), { randomBytes } = require("crypto");
const [src, dst] = process.argv.slice(2);
const token = (n) => randomBytes(n).toString("base64url");
const generated = {
  JWT_SECRET: token(48), INTERNAL_SECRET: token(48), REDIS_PASSWORD: token(24), S3_SECRET_KEY: token(24),
  AI_CREDENTIALS_KEY: randomBytes(32).toString("base64").replace(/\+/g, "-").replace(/\//g, "_"), // llave Fernet
};
const out = fs.readFileSync(src, "utf8").split(/\r?\n/).map((line) => {
  const i = line.indexOf("="), key = line.slice(0, i);
  return i > 0 && !key.startsWith("#") && line.slice(i + 1) === "" && key in generated ? `${key}=${generated[key]}` : line;
});
fs.writeFileSync(dst, out.join("\n").trimEnd() + "\n", { mode: 0o600, flag: "wx" });
JS
  echo ".env creado con secretos de desarrollo"
fi

say "Paquetes del sistema"
# WeasyPrint (PDF de la cotización) necesita Pango; son los mismos paquetes que services/core-api/Dockerfile.
if apt_install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core; then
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
    # Sin uv se usa el Python de la máquina; el .lock está resuelto para 3.11 (instala uv para obtenerlo exacto).
    py=$(command -v python3.11 || command -v python3 || command -v python) || die "Falta Python 3.11 (o uv)"
    "$py" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 11))' || echo "AVISO: $("$py" --version), no 3.11; instala uv"
    [ -d "$dir/.venv" ] || "$py" -m venv "$dir/.venv"
    "$(venv_python "$svc")" -m pip install -q -r "$dir/requirements-dev.lock"
  fi
  echo "$svc: $("$(venv_python "$svc")" --version)"
done

say "PostgreSQL y Redis"
bash scripts/deps.sh up

say "Web y app móvil"
# npm ci borra node_modules: solo se corre cuando package-lock.json cambió desde la última instalación.
for app in apps/web apps/mobile; do
  if [ ! -f "$app/node_modules/.package-lock.json" ] || [ "$app/package-lock.json" -nt "$app/node_modules/.package-lock.json" ]; then
    npm ci --prefix "$app" --no-audit --no-fund
  fi
done
# Chromium de Playwright. Si la red bloquea su descarga (VM de Claude), las pruebas usan el Chromium que ya traiga la
# máquina en $PLAYWRIGHT_BROWSERS_PATH (lib.sh: pw_chromium).
pw_flags=""; [ "$(uname -s)" = Linux ] && pw_flags="--with-deps"   # --with-deps usa sudo si no es root
if ! (cd apps/web && npx playwright install $pw_flags chromium) >"$ROOT/.verify-run/playwright-install.log" 2>&1; then
  fallback="$(pw_chromium)"
  [ -n "$fallback" ] || { tail -5 "$ROOT/.verify-run/playwright-install.log"; die "No se pudo instalar Chromium de Playwright."; }
  echo "Descarga de Chromium bloqueada; se usa $fallback"
fi
echo "apps/web y apps/mobile listos"

say "Listo. Siguiente: bash scripts/check.sh"
