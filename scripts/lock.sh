#!/usr/bin/env bash
# Regenera services/<servicio>/requirements-dev.lock: versiones exactas para Linux, macOS y Windows (Python 3.11).
# setup.sh instala desde el .lock, así cada clon y cada VM prueban con las mismas versiones.
# Corre esto después de cambiar un requirements*.txt y sube el .lock en el mismo commit.
# Uso: bash scripts/lock.sh [--upgrade]
set -euo pipefail
. "$(dirname "$0")/lib.sh"
command -v uv >/dev/null || die "Necesita uv: https://docs.astral.sh/uv/getting-started/installation/"
for svc in $SERVICES; do
  dir="$ROOT/services/$svc"
  (cd "$dir" && uv pip compile -q --universal --python-version 3.11 ${1:-} requirements-dev.txt -o requirements-dev.lock)
  echo "$svc: $(grep -c '==' "$dir/requirements-dev.lock") paquetes fijados"
done
