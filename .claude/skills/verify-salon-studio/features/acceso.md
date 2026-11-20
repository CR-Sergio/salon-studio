# Acceso: login, sesión y verificación en dos pasos

`/login` muestra "Iniciar sesión" con "Correo electrónico", "Contraseña" y el botón "Entrar". Después de entrar, PLATFORM_OWNER va a `/plataforma` y ADMIN o SALES van a `/dashboard`. Si la cuenta tiene TOTP aparece un segundo paso, "Verificación en dos pasos" ("Código de verificación", "Verificar"), que acepta el código de la app o un código de respaldo.

## Sub-features

- `acc-login` entrar y cerrar sesión: "Cerrar sesión" en el portal, "Salir" en /plataforma. Sin sesión, cualquier página del portal manda a `/login`.
- `acc-error` con una contraseña mala sale el alert "Correo o contraseña incorrectos".
- `acc-totp-alta` el dueño de la plataforma sin TOTP pasa por "Generar código QR" → "Código de 6 dígitos" → "Activar" → lista "Códigos de respaldo" (10) → "Ya los guardé, continuar".
- `acc-totp-login` entrar con TOTP o con un código de respaldo (de un solo uso).

## How to get to it (user POV)

- `/login` directo, o cualquier ruta del portal sin sesión.

## Driving it with the built-in browser

Preconditions: `verify.sh up` recién hecho; el dueño `plataforma@salon-studio.example` arranca sin TOTP.

- **Carlos.** Entra → URL `/dashboard`. "Cerrar sesión" → `/login`. Abre `/dashboard` → vuelve a `/login`.
- **Dueño.** Entra → `/plataforma` muestra "Verificación en dos pasos".
  1. Pulsa "Generar código QR" y lee la clave en `data-testid="totp-secret"`.
  2. Calcula el código: `services/core-api/.venv/Scripts/python -c "import pyotp;print(pyotp.TOTP('<clave>').now())"`. También sirve `totpCode()` de `apps/web/e2e/helpers.ts`.
  3. Escríbelo en "Código de 6 dígitos" y pulsa "Activar".
  4. Guarda los 10 códigos y pulsa "Ya los guardé, continuar" → nav "Plataforma".
- **Segundo paso.** "Salir", entra de nuevo, escribe un código de respaldo y pulsa "Verificar" → `/plataforma`.
- **Lado del dato.**
  - `POST /api/v1/auth/login` con `X-Client-Type: native` devuelve `{mfa_required: true, mfa_token}`.
  - El mismo respaldo en `/api/v1/auth/login/totp` da 401.
  - `GET /api/v1/auth/me` devuelve `totp_enabled: true`.
  - Tras "Cerrar sesión", el Bearer anterior da 401 (sube `session_version`).

## Gotchas

- Desde la web no se puede cambiar el TOTP una vez activo, porque cambiarlo pide `current_code`. El siguiente `up` recrea la base.
- Un código TOTP no sirve dos veces en la misma ventana de 30 s: para el segundo login espera al código nuevo o usa un respaldo. El `mfa_token` dura 5 min.
- 5 códigos malos bloquean la cuenta 15 min (`TOTP_LOCKED`). 10 contraseñas malas en 5 min por correo+IP también la bloquean; ese límite vive en memoria y lo borra el siguiente `up`.
- Con cookie, las peticiones que escriben exigen `X-CSRF-Token` (sin él, 403 `CSRF_FAILED`). Por eso las lecturas por API de este mapa usan Bearer.
- `/login` no redirige a quien ya tiene sesión.
