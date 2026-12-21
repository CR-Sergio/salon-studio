# Funciones compartidas por scripts/*.sh. Se carga con `. scripts/lib.sh`; no se ejecuta solo.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICES="core-api whatsapp-broker ai-pipeline"

say() { printf '\n== %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"

# Instala paquetes de Debian/Ubuntu que falten. Sin apt-get no hace nada y devuelve 1.
apt_install() {
  command -v apt-get >/dev/null && [ "$(uname -s)" = Linux ] || return 1
  dpkg -s "$@" >/dev/null 2>&1 && return 0
  say "Instalando $*"
  $SUDO apt-get update -qq
  $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >/dev/null
}

# Python del .venv de un servicio: bin/ en Linux y macOS, Scripts/ en Windows (Git Bash).
venv_python() {
  local venv="$ROOT/services/$1/.venv"
  if [ -x "$venv/bin/python" ]; then echo "$venv/bin/python"; else echo "$venv/Scripts/python.exe"; fi
}

# La base de desarrollo responde en 127.0.0.1:5433 (docker compose o el cluster nativo de scripts/deps.sh).
db_ready() {
  if command -v pg_isready >/dev/null 2>&1; then pg_isready -q -h 127.0.0.1 -p 5433 -U salon; return; fi
  "$(venv_python core-api)" -c "import psycopg; psycopg.connect('postgresql://salon:salon@127.0.0.1:5433/postgres', connect_timeout=2).close()" >/dev/null 2>&1
}

redis_password() { sed -n 's/^REDIS_PASSWORD=//p' "$ROOT/.env" 2>/dev/null | tr -d '\r'; }

redis_ready() {
  if command -v redis-cli >/dev/null; then
    [ "$(REDISCLI_AUTH="$(redis_password)" redis-cli -h 127.0.0.1 -p 6379 ping 2>/dev/null)" = PONG ]; return
  fi
  "$(venv_python whatsapp-broker)" -c "import redis,sys; redis.Redis(port=6379, password=sys.argv[1] or None, socket_timeout=2).ping()" "$(redis_password)" >/dev/null 2>&1
}

# Chromium para Playwright cuando la versión que pide @playwright/test no se pudo descargar: el más nuevo que la
# máquina ya trae en $PLAYWRIGHT_BROWSERS_PATH. Vacío si Playwright tiene el suyo o no hay ninguno.
pw_chromium() {
  [ -n "${PLAYWRIGHT_BROWSERS_PATH:-}" ] || return 0
  (cd "$ROOT/apps/web" && node -e "require('fs').accessSync(require('playwright-core').chromium.executablePath())" 2>/dev/null) && return 0
  ls -d "$PLAYWRIGHT_BROWSERS_PATH"/chromium-*/chrome-linux*/chrome 2>/dev/null | sort -V | tail -1
}

# Cualquier respuesta HTTP en 8333 cuenta (SeaweedFS responde 403 sin llaves); conexión rechazada no.
s3_ready() { curl -s -o /dev/null --max-time 2 http://127.0.0.1:8333/; }
