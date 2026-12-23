#!/usr/bin/env bash
# Levanta o actualiza la demo privada en esta PC (Docker Desktop + Git Bash). Se puede correr de nuevo sin perder datos.
# La primera vez necesita estas variables; después salen de deploy/demo/.env, que git ignora:
#   PUBLIC_URL        el link, con https://
#   TUNNEL_TOKEN      el token del túnel de Cloudflare
#   DEMO_ACCESS_KEY   la clave de la página de entrada (12 caracteres o más)
#   DEMO_PASSWORD     la contraseña de los usuarios de demo (solo cuenta al crear los datos)
# Uso: bash deploy/demo/up.sh          Apagar: docker compose -f deploy/demo/compose.yml down   (con -v borra los datos)
# Si Docker Desktop en Windows se queda en "Starting" (docker/desktop-feedback#907), antepón:
#   DOCKER_HOST=npipe:////./pipe/docker_engine_linux
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  : "${PUBLIC_URL:?}" "${TUNNEL_TOKEN:?}" "${DEMO_ACCESS_KEY:?}" "${DEMO_PASSWORD:?}"
  (umask 077; {
    for v in PUBLIC_URL TUNNEL_TOKEN DEMO_ACCESS_KEY DEMO_PASSWORD; do echo "$v=${!v}"; done
    for v in JWT_SECRET INTERNAL_SECRET S3_SECRET_KEY; do echo "$v=$(openssl rand -hex 32)"; done
    echo "AI_CREDENTIALS_KEY=$(openssl rand -base64 32 | tr '+/' '-_')"
  } > .env.tmp)
  mv .env.tmp .env
fi
docker compose -f compose.yml up -d --build --wait
docker compose -f compose.yml ps
