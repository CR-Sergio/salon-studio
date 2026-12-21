#!/usr/bin/env bash
# Hook SessionStart de Claude Code (.claude/settings.json). Lo que imprime entra al contexto del agente.
# En la nube (CLAUDE_CODE_REMOTE=true) cada sesión arranca sin procesos: si el snapshot ya trae los .venv y
# node_modules (.claude/cloud/setup.sh) solo levanta PostgreSQL y Redis; si no, corre setup.sh completo.
# En la PC de MrM solo revisa, para no tardar en cada sesión. Nunca bloquea la sesión.
. "$(dirname "$0")/lib.sh"
cd "$ROOT" || exit 0
LOG="$ROOT/.verify-run/session-start.log"; mkdir -p "$(dirname "$LOG")"

installed() { [ -d services/core-api/.venv ] && [ -d services/whatsapp-broker/.venv ] && [ -d services/ai-pipeline/.venv ] && [ -d apps/web/node_modules ] && [ -f .env ]; }

if [ "${CLAUDE_CODE_REMOTE:-}" = true ]; then
  if { installed && bash scripts/deps.sh up || bash scripts/setup.sh; } >"$LOG" 2>&1; then
    echo "Entorno listo (scripts/setup.sh). Gate: bash scripts/check.sh"
  else
    echo "WARNING: scripts/setup.sh falló; arréglalo antes de trabajar. Últimas líneas ($LOG):"
    tail -15 "$LOG"
  fi
elif ! installed || ! bash scripts/deps.sh status >/dev/null 2>&1; then
  echo "WARNING: el entorno no está completo. Corre: bash scripts/setup.sh"
fi

if ! find "$HOME/.claude/plugins" -path '*skills/poteto-mode/SKILL.md' 2>/dev/null | grep -q .; then
  echo "WARNING: pstack no está instalado. Este repo trabaja con pstack: /plugin install pstack@pstack-claude"
fi
exit 0
