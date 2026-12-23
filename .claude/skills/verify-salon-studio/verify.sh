#!/usr/bin/env bash
# Instancia de verificación de Salón Studio: core-api (8011) + whatsapp-broker (8014) + web (3011) + app de recepción (3012) sobre la base salon_e2e
# (recreada con migraciones y seed en cada `up`). Uso, desde la raíz del repo, en Git Bash (Windows) o bash (Linux, macOS):
#   bash .claude/skills/verify-salon-studio/verify.sh up       # arranca, espera a que la web sirva /login y abre el Chromium de control-salon
# No pases la salida de `up` por una tubería (| tail): los servidores heredan la tubería y el comando nunca termina.
#   bash .claude/skills/verify-salon-studio/verify.sh doctor   # ¿vale la pena manejar esta instancia?
#   bash .claude/skills/verify-salon-studio/verify.sh down     # mata SOLO lo que arrancó `up` (por PID)
# Nunca imprime llaves: los e2e_server.py leen el .env por su cuenta.
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
. "$ROOT/scripts/lib.sh"   # venv_python, pw_chromium
RUN="$ROOT/.verify-run"            # PIDs y logs de esta instancia (git-ignorado)
API=8011 BROKER=8014 WEB=3011 DOOR=3012
CORE="$ROOT/services/core-api" BRK="$ROOT/services/whatsapp-broker" WEBDIR="$ROOT/apps/web"
PY_CORE="$(venv_python core-api)" PY_BRK="$(venv_python whatsapp-broker)"
WINDOWS=0; case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) WINDOWS=1 ;; esac
export PLAYWRIGHT_CHROMIUM_EXECUTABLE="${PLAYWRIGHT_CHROMIUM_EXECUTABLE:-$(pw_chromium)}"  # control-salon.mjs

port_pid() { # PID que escucha en el puerto (para apagar exactamente lo nuestro)
  if [ $WINDOWS = 1 ]; then
    netstat -ano | tr -d '\r' | awk -v p=":$1" '$2 ~ p"$" && $4 == "LISTENING" {print $5; exit}'
  else
    # lsof a veces no ve el socket (VM de Claude); fuser sí
    { lsof -tiTCP:"$1" -sTCP:LISTEN 2>/dev/null; fuser "$1/tcp" 2>/dev/null; } | tr -s ' ' '\n' | grep -m1 '[0-9]' 
  fi
}

wait_url() { # url, segundos
  for _ in $(seq "$2"); do curl -fs -o /dev/null "$1" && return 0; sleep 1; done
  echo "NO RESPONDE: $1 (revisa .verify-run/*.log); apago lo que arrancó" >&2; record_all; down; return 1
}

record_all() { # tras un fallo, registra a quien ya escuche en nuestros puertos para que down lo apague
  for pair in api:$API broker:$BROKER web:$WEB door:$DOOR; do
    pid=$(port_pid "${pair#*:}"); n=${pair%%:*}
    [ -n "$pid" ] && ! grep -q "^$n " "$RUN/pids" 2>/dev/null && echo "$n $pid" >>"$RUN/pids"
  done
}

up() {
  [ -f "$RUN/pids" ] && { echo "Ya hay una instancia (corre down primero)"; exit 1; }
  for p in $API $BROKER $WEB $DOOR; do [ -n "$(port_pid $p)" ] && { echo "El puerto $p está ocupado por otro proceso; no lo toco"; exit 1; }; done
  mkdir -p "$RUN"
  bash "$ROOT/scripts/deps.sh" up >/dev/null || { echo "scripts/deps.sh falló: ¿Docker Desktop arriba? (en Linux sin Docker usa PostgreSQL y Redis nativos)"; exit 1; }
  (cd "$CORE" && E2E_API_PORT=$API CORS_ORIGINS="http://localhost:$WEB,http://localhost:$DOOR" WEB_PUBLIC_URL="http://localhost:$WEB" E2E_FAKE_RENDER=1 COOKIE_SECURE=0 \
     WHATSAPP_SIMULATOR=1 WHATSAPP_BROKER_URL="http://127.0.0.1:$BROKER" FEATURES_DISABLED= \
     "$PY_CORE" scripts/e2e_server.py >"$RUN/api.log" 2>&1 &)
  wait_url "http://127.0.0.1:$API/health" 120 || exit 1   # la base ya está migrada y sembrada
  echo "api $(port_pid $API)" >>"$RUN/pids"
  (cd "$BRK" && E2E_BROKER_PORT=$BROKER E2E_CORE_API_URL="http://127.0.0.1:$API" \
     "$PY_BRK" scripts/e2e_server.py >"$RUN/broker.log" 2>&1 &)
  wait_url "http://127.0.0.1:$BROKER/health" 60 || exit 1
  echo "broker $(port_pid $BROKER)" >>"$RUN/pids"
  (cd "$WEBDIR" && CORE_API_URL="http://127.0.0.1:$API" NEXT_DIST_DIR=.next-verify npx next dev -p $WEB >"$RUN/web.log" 2>&1 &)
  wait_url "http://localhost:$WEB/login" 240 || exit 1
  echo "web $(port_pid $WEB)" >>"$RUN/pids"
  # La app de recepción (apps/mobile) en su versión web: la misma lógica y pantallas que en el teléfono
  (cd "$ROOT/apps/mobile" && EXPO_NO_TELEMETRY=1 EXPO_OFFLINE=1 EXPO_PUBLIC_API_URL="http://127.0.0.1:$API" npx expo export --platform web --output-dir "$RUN/door" >"$RUN/door.log" 2>&1) \
    || { echo "expo export falló (revisa .verify-run/door.log); apago lo que arrancó"; down; exit 1; }
  ("$PY_CORE" -m http.server $DOOR --directory "$RUN/door" >>"$RUN/door.log" 2>&1 &)
  wait_url "http://localhost:$DOOR/" 20 || exit 1
  echo "door $(port_pid $DOOR)" >>"$RUN/pids"
  node "$ROOT/.claude/skills/verify-salon-studio/control-salon.mjs" start   # Chromium vivo entre comandos de control-salon
  echo "LISTO: web http://localhost:$WEB · recepción http://localhost:$DOOR · API http://127.0.0.1:$API · broker http://127.0.0.1:$BROKER"
}

doctor() {
  ok=0
  [ -f "$RUN/pids" ] || { echo "sin instancia (.verify-run/pids no existe)"; exit 1; }
  while read -r name pid; do  # el puerto sigue siendo de NUESTRO proceso
    port=$(case $name in api) echo $API;; broker) echo $BROKER;; web) echo $WEB;; door) echo $DOOR;; esac)
    [ "$(port_pid $port)" = "$pid" ] && echo "$name: puerto $port de nuestro PID $pid" || { echo "$name: el puerto $port ya no es de $pid"; ok=1; }
  done <"$RUN/pids"
  for u in "http://127.0.0.1:$API/health" "http://127.0.0.1:$BROKER/health" "http://localhost:$WEB/login" "http://localhost:$DOOR/"; do
    curl -fs -o /dev/null "$u" && echo "OK $u" || { echo "FALLA $u"; ok=1; }
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://localhost:$WEB/api/v1/auth/login" -H 'Content-Type: application/json' \
    -H 'X-Client-Type: native' -d '{"email":"mariana@salon-studio.example","password":"salon2026"}')
  [ "$code" = 200 ] && echo "OK login de Mariana por el proxy de la web" || { echo "FALLA login ($code)"; ok=1; }
  exit $ok
}

down() {
  node "$ROOT/.claude/skills/verify-salon-studio/control-salon.mjs" stop 2>/dev/null
  [ -f "$RUN/pids" ] || { echo "nada que apagar"; return 0; }
  while read -r name pid; do  # el árbol de ese PID (npx → next) y nada más
    if [ -n "$pid" ]; then
      if [ $WINDOWS = 1 ]; then taskkill //PID "$pid" //T //F >/dev/null 2>&1; else kill "$pid" 2>/dev/null; fi
    fi
    echo "apagado $name ($pid)"
  done <"$RUN/pids"
  rm -f "$RUN/pids"   # los logs se quedan en .verify-run/ para revisar
}

case "${1:-}" in up) up ;; doctor) doctor ;; down) down ;; *) echo "uso: verify.sh up|doctor|down"; exit 2 ;; esac
