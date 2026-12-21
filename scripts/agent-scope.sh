#!/usr/bin/env bash
# Límites de un agente que escribe código (fixer), comprobados sobre su diff contra la base. Lo corren el fixer antes de
# detenerse y el líder antes de integrar. Las reglas están en .claude/agents/fixer.md; este script es lo que las hace cumplir.
#   Sale con 1 si el diff rompe un límite duro; con 0 si no. "AVISO: zona roja" no falla: exige al agente reviewer.
# Uso: bash scripts/agent-scope.sh [base] [head]   (por defecto origin/main y HEAD)
set -uo pipefail
. "$(dirname "$0")/lib.sh"
cd "$ROOT" || exit 1
BASE="${1:-origin/main}" HEAD_REF="${2:-HEAD}"
MAX_CODE_LINES="${AGENT_SCOPE_MAX_LINES:-250}"
MB="$(git merge-base "$BASE" "$HEAD_REF")" || die "no hay merge-base entre $BASE y $HEAD_REF"

errors=() warnings=()
# --no-renames: un renombre cuenta como borrar y crear, así no se esconde un cambio a un archivo protegido
while IFS=$'\t' read -r status path; do
  case "$path" in
    docs/Requerimientos_Tecnicos_*|docs/Definicion_Operativa_*|CLAUDE.md|AGENTS.md|.claude/*|scripts/*|.github/*|mockups-stitch/*)
      errors+=("$path: archivo del esqueleto o de la arquitectura agéntica; un fixer no lo toca") ;;
    */requirements*.txt|*/requirements-dev.lock|*/package.json|*/package-lock.json)
      errors+=("$path: dependencias nuevas o cambiadas; eso es una decisión, no un arreglo") ;;
    services/*/alembic/versions/*)
      if [ "$status" != A ]; then errors+=("$path: se editó una migración existente; solo se agrega una nueva")
      else warnings+=("$path: migración nueva (zona roja)"); fi ;;
  esac
  case "$path" in
    */tests/*|apps/web/e2e/*)
      if [ "$status" != A ]; then errors+=("$path: prueba que ya existe en la base ($status); se agrega una nueva, no se edita"); fi ;;
  esac
  case "$path" in
    */security.py|*/totp.py|*/routers/auth.py|*/routers/platform.py|*/routers/public.py|*/hosts.py|*/proposals.py|*/passes.py|*/modules.py)
      warnings+=("$path: zona roja (auth, multi-tenant, enlaces firmados o pagos)") ;;
  esac
done < <(git diff --no-renames --name-status "$MB" "$HEAD_REF")

while read -r path; do
  errors+=("$path: enlace simbólico nuevo (¿un .venv o node_modules del worktree?); no se commitea")
done < <(git diff --no-renames --summary "$MB" "$HEAD_REF" | awk '$1=="create" && $3=="120000" {print $4}')

code_lines=$(git diff --no-renames --numstat "$MB" "$HEAD_REF" -- . ':(exclude)*/tests/*' ':(exclude)apps/web/e2e/*' ':(exclude)docs/*' \
  | awk '{ if ($1 != "-") s += $1 + $2 } END { print s + 0 }')
[ "$code_lines" -le "$MAX_CODE_LINES" ] || errors+=("$code_lines líneas de código cambiadas (tope $MAX_CODE_LINES): pasa por /pstack:architect y divide el issue")

new_tests=$(git diff --no-renames --name-status "$MB" "$HEAD_REF" | awk -F'\t' '$1=="A" && ($2 ~ /\/tests\// || $2 ~ /^apps\/web\/e2e\//)' | wc -l)
first_commit_files=$(git log --reverse --format=%H "$MB..$HEAD_REF" | head -1 | xargs -r git show --name-only --format= )
if [ "$new_tests" -eq 0 ]; then errors+=("sin prueba nueva: el arreglo de un bug llega con la prueba que lo reproduce")
elif ! grep -qE '(/tests/|^apps/web/e2e/)' <<<"$first_commit_files" || grep -vqE '(/tests/|^apps/web/e2e/|^docs/)' <<<"$first_commit_files"; then
  errors+=("el primer commit debe traer solo la prueba que falla (y docs); el arreglo va en un commit posterior")
fi

say "agent-scope $MB..$HEAD_REF · $code_lines líneas de código · $new_tests prueba(s) nueva(s)"
for w in "${warnings[@]}"; do echo "AVISO: $w → antes de integrar, el agente reviewer"; done
if [ ${#errors[@]} -eq 0 ]; then echo "agent-scope: dentro de los límites"; exit 0; fi
for e in "${errors[@]}"; do echo "FUERA DE LÍMITE: $e"; done
exit 1
