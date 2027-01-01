#!/usr/bin/env bash
# El gate único: lo corren igual MrM, cada hilo o VM de Claude y CI. Si falla, el trabajo no está terminado.
#   fast (por defecto): pytest de core-api, whatsapp-broker y ai-pipeline (sin GPU); lint, tipos y formato de apps/web;
#         tipos y pruebas de apps/mobile (la puerta sin internet).
#   full: fast + las pruebas de interfaz de Playwright (apps/web/e2e) contra servidores de prueba con su propia base.
#         Necesita Docker (el S3 de docker compose): corre en CI, en la PC de MrM y en claude.ai (scripts/deps.sh).
# Requiere bash scripts/setup.sh. Uso: bash scripts/check.sh [fast|full]
set -uo pipefail
. "$(dirname "$0")/lib.sh"
MODE="${1:-fast}"
case "$MODE" in fast|full) ;; *) die "uso: bash scripts/check.sh [fast|full]" ;; esac

failed=()
run() { # nombre, directorio, comando...
  local name="$1" dir="$2"; shift 2
  say "$name"
  if (cd "$ROOT/$dir" && "$@"); then echo "OK: $name"; else echo "FALLÓ: $name"; failed+=("$name"); fi
}

deps_ready() { bash "$ROOT/scripts/deps.sh" status && { [ "$MODE" = fast ] || s3_ready; }; }
deps_ready || bash "$ROOT/scripts/deps.sh" up || die "Faltan PostgreSQL o Redis: corre bash scripts/setup.sh"

run "core-api · pytest" services/core-api "$(venv_python core-api)" -m pytest -q -p no:cacheprovider
run "whatsapp-broker · pytest" services/whatsapp-broker "$(venv_python whatsapp-broker)" -m pytest -q -p no:cacheprovider
run "ai-pipeline · pytest (sin GPU)" services/ai-pipeline "$(venv_python ai-pipeline)" -m pytest -q -p no:cacheprovider -m "not gpu"
run "web · lint" apps/web npm run -s lint
run "web · tipos" apps/web npm run -s typecheck
run "web · formato y geometría" apps/web npm run -s check:format
run "móvil · tipos" apps/mobile npm run -s typecheck
run "móvil · pruebas" apps/mobile npm test --silent

if [ "$MODE" = full ]; then
  s3_ready || die "check.sh full necesita el S3 de docker compose (storage) en 127.0.0.1:8333; sin Docker usa check.sh fast"
  export PLAYWRIGHT_CHROMIUM_EXECUTABLE="${PLAYWRIGHT_CHROMIUM_EXECUTABLE:-$(pw_chromium)}"
  run "web · Playwright e2e" apps/web npx playwright test --reporter=line
fi

say "Resumen ($MODE)"
if [ ${#failed[@]} -eq 0 ]; then echo "check $MODE: TODO EN VERDE"; exit 0; fi
printf 'FALLÓ: %s\n' "${failed[@]}"
exit 1
