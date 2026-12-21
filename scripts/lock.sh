#!/usr/bin/env bash
# Regenera services/<servicio>/requirements-dev.lock: versiones exactas para Linux, macOS y Windows (Python 3.11).
# setup.sh instala desde el .lock, así cada clon y cada VM prueban con las mismas versiones.
# Corre esto después de cambiar un requirements*.txt y sube el .lock en el mismo commit.
# --check: no escribe; falla si algún .lock no corresponde a su requirements*.txt (lo corre CI).
# Uso: bash scripts/lock.sh [--upgrade|--check]
set -euo pipefail
. "$(dirname "$0")/lib.sh"
command -v uv >/dev/null || die "Necesita uv: https://docs.astral.sh/uv/getting-started/installation/"
MODE="${1:-}"
case "$MODE" in ""|--upgrade|--check) ;; *) die "uso: bash scripts/lock.sh [--upgrade|--check]" ;; esac
stale=0
for svc in $SERVICES; do
  dir="$ROOT/services/$svc"
  if [ "$MODE" = --check ]; then
    # Sin --upgrade, uv conserva las versiones del .lock: solo cambia si un requirements*.txt pide otra cosa.
    tmp="$(mktemp)"; cp "$dir/requirements-dev.lock" "$tmp"
    (cd "$dir" && uv pip compile -q --universal --python-version 3.11 requirements-dev.txt -o "$tmp")
    diff -q <(grep -v '^#' "$dir/requirements-dev.lock") <(grep -v '^#' "$tmp") >/dev/null \
      && echo "$svc: .lock al día" || { echo "$svc: .lock desactualizado; corre bash scripts/lock.sh"; stale=1; }
    rm -f "$tmp"
  else
    (cd "$dir" && uv pip compile -q --universal --python-version 3.11 $MODE requirements-dev.txt -o requirements-dev.lock)
    echo "$svc: $(grep -c '==' "$dir/requirements-dev.lock") paquetes fijados"
  fi
done
exit $stale
