# Acceso: login, sesión y verificación en dos pasos

`/login` muestra "Iniciar sesión" con "Correo electrónico", "Contraseña" y el botón "Entrar". Después de entrar, PLATFORM_OWNER va a `/plataforma` y ADMIN o SALES van a `/dashboard`. Si la cuenta tiene TOTP aparece un segundo paso, "Verificación en dos pasos" ("Código de verificación", "Verificar"), que acepta el código de la app o un código de respaldo.

## Sub-features

- `acc-login` entrar y cerrar sesión: "Cerrar sesión" en el portal, "Salir" en /plataforma. Sin sesión, cualquier página del portal manda a `/login`.
- `acc-error` con una contraseña mala sale el alert "Correo o contraseña incorrectos".
- `acc-totp-alta` el dueño de la plataforma sin TOTP pasa por "Generar código QR" → "Código de 6 dígitos" → "Activar" → lista "Códigos de respaldo" (10) → "Ya los guardé, continuar".
- `acc-totp-login` entrar con TOTP o con un código de respaldo (de un solo uso).

## How to get to it (user POV)

- `/login` directo, o cualquier ruta del portal sin sesión.

## Driving it with control-salon

Preconditions: `verify.sh up` recién hecho; el dueño `plataforma@salon-studio.example` arranca sin TOTP. No corras `cs module` antes de esta receta.

- **Carlos.**
  1. `cs login carlos` → `sesión de carlos · /dashboard`.
  2. `cs click --role button --name "Cerrar sesión"` y luego `cs wait-settle` → `quieto en /login`.
  3. `cs goto /dashboard` → `en /login · …`.
- **Error.** En `/login`, `cs fill --css 'input[name="email"]' --value carlos@salon-studio.example`, `cs fill --css 'input[name="password"]' --value mala-123` y `cs click --role button --name Entrar`. Luego `cs wait-text "Correo o contraseña incorrectos"` → `visible: …`.
- **Dueño.** `cs login plataforma` → `sesión de plataforma · /plataforma` (sin TOTP todavía no hay segundo paso). Después `cs wait-text "Verificación en dos pasos"`.
  1. `cs click --role button --name "Generar código QR"` y luego `cs snapshot --path .verify-run/totp-alta.txt`. La clave está en el `code` que sigue a "Escribe esta clave en la app:" (`data-testid="totp-secret"`). No la copies en el chat ni en la evidencia.
  2. Guarda la clave sin imprimirla, para que `cs login plataforma`, `--as plataforma` y `cs module` entren como el dueño: `K=$(sed -n 's/.*- code: //p' .verify-run/totp-alta.txt | tr -d '" '); printf '{"secret":"%s"}' "$K" > .verify-run/platform.json`.
  3. Calcula el código: `C=$(services/core-api/.venv/Scripts/python -c "import json,pyotp;print(pyotp.TOTP(json.load(open('.verify-run/platform.json'))['secret']).now())")`.
  4. `cs fill --label "Código de 6 dígitos" --value $C` y `cs click --role button --name Activar`. Después `cs wait-text "Códigos de respaldo"`.
  5. `cs snapshot --path .verify-run/totp-respaldo.txt`: ahí están los 10 códigos (`listitem: XXXXX-XXXXX`). Toma uno sin imprimirlo: `R=$(sed -n 's/.*listitem: //p' .verify-run/totp-respaldo.txt | head -1)`. Luego `cs click --role button --name "Ya los guardé, continuar"` y `cs snapshot` → nav "Plataforma".
- **Segundo paso con un código de respaldo.** `cs login plataforma` pasa el segundo paso con el TOTP; el respaldo se prueba a mano:
  1. `cs click --role button --name Salir` y luego `cs goto /login`.
  2. `cs fill --css 'input[name="email"]' --value plataforma@salon-studio.example`, `cs fill --css 'input[name="password"]' --value salon2026` y `cs click --role button --name Entrar`.
  3. `cs wait-text "Verificación en dos pasos"`, `cs fill --label "Código de verificación" --value "$R"` y `cs click --role button --name Verificar`. El transcript tapa el código.
  4. `cs wait-settle` → `quieto en /plataforma`.
- **Lado del dato.**
  - `cs api-post /auth/login --json '{"email":"plataforma@salon-studio.example","password":"salon2026"}' --expr "d => d.mfa_required"` → `true`.
  - El mismo respaldo da 401:
    1. `MFA=$(cs api-post /auth/login --json '{"email":"plataforma@salon-studio.example","password":"salon2026"}' --expr "d => d.mfa_token")`.
    2. `cs api-post /auth/login/totp --json "{\"mfa_token\":\"$MFA\",\"code\":\"$R\"}"` → `401 … TOTP_INVALID`. El transcript tapa el `mfa_token` y el código.
  - `cs api-get /auth/me --as plataforma --expr "d => d.totp_enabled"` → `true`.
  - **No traducible con control-salon:** "Tras Cerrar sesión, el Bearer anterior da 401" (sube `session_version`): `api-get` pide un token nuevo en cada llamada, así que no puede guardar uno viejo.

## Gotchas

- Desde la web no se puede cambiar el TOTP una vez activo, porque cambiarlo pide `current_code`. El siguiente `up` recrea la base.
- Si `cs module` corrió antes que esta receta, el dueño ya tiene TOTP (con la clave en `.verify-run/platform.json`) y `acc-totp-alta` ya no se puede ver: haz `verify.sh down` y `up`.
- `api-post` manda el Bearer de Mariana aunque la ruta no lo pida. `/auth/login` lo ignora.
- Un código TOTP no sirve dos veces en la misma ventana de 30 s: para el segundo login espera al código nuevo o usa un respaldo. El `mfa_token` dura 5 min.
- 5 códigos malos bloquean la cuenta 15 min (`TOTP_LOCKED`). 10 contraseñas malas en 5 min por correo+IP también la bloquean; ese límite vive en memoria y lo borra el siguiente `up`.
- Con cookie, las peticiones que escriben exigen `X-CSRF-Token` (sin él, 403 `CSRF_FAILED`). Por eso `cs api-*` usa Bearer.
- `/login` no redirige a quien ya tiene sesión. `cs login` borra las cookies antes de entrar.
