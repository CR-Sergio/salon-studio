# Plataforma (dueño del SaaS)

Solo entra el PLATFORM_OWNER `plataforma@salon-studio.example`. Cualquier otro rol que abra `/plataforma` termina en `/dashboard`. Mientras no active TOTP, el panel muestra la configuración de TOTP en vez de su contenido, y la API responde 403 `TOTP_SETUP_REQUIRED`.

## Sub-features

- `pl-tenants` `/plataforma`, "Salones y planes": "Nuevo salón" y "Editar <tenant>" con módulos y límites ("Renders al mes", "Mensajes WhatsApp al mes", "Usuarios", "Recintos"). Un módulo quitado le aparece al salón con candado ("Disponible en tu plan").
- `pl-ia` `/plataforma/ia`, "Procesamiento IA": "Guardar credenciales" de RunPod (la llave nunca se muestra completa), "Probar conexión", "Activar" (deshabilitado sin una prueba aprobada), respaldo, modelo del bot e historial.
- `pl-whatsapp` `/plataforma/whatsapp`: tarjeta "WhatsApp de <tenant>" con "Conectar número de Meta" / "Cambiar credenciales" y "Probar conexión", más la tabla "Cola de fallidos".

## How to get to it (user POV)

- Login con la cuenta del dueño → `/plataforma`, con el nav "Plataforma".

## Driving it with control-salon

Preconditions: activa el TOTP del dueño con la receta de [acceso.md](acceso.md) (`acc-totp-alta`), incluido guardar la clave en `.verify-run/platform.json`. Hay que hacerlo en cada `up`, porque el seed no trae un secreto TOTP.

**Entrar como el dueño.** `cs login plataforma` → `sesión de plataforma · /plataforma`. Llena el código TOTP con la clave de `.verify-run/platform.json`; si el código de esa ventana de 30 s ya se usó (por otro `--as plataforma` o `cs module`), espera a la siguiente.

- **Tenants.**
  1. `cs click --role button --name "Editar Hacienda Demo"`.
  2. `cs click --role checkbox --name "Ambientación IA"`, que la desmarca (es la casilla `AMBIENTACION_IA`).
  3. `cs fill --css 'input[name="max_renders_month"]' --value 30` y `cs click --role button --name Guardar --exact`.
  4. `cs wait-text "0 / 30"` → la fila de Hacienda Demo muestra el uso.
  5. Como su ADMIN: `cs login admin2` y `cs snapshot | grep "Ambientación IA lock"` → en el menú, "Ambientación IA" sale sin link y con el candado (`title` "Disponible en tu plan"). Hacienda Demo no tiene recintos, así que `/recintos` no muestra la región de fotos (donde también saldría "Disponible en tu plan").
  6. Al terminar, `cs module AMBIENTACION_IA on --as admin2`, para no dejar al salón sin el módulo. Después vuelve a entrar con `cs login plataforma`.
- **IA.**
  1. `cs goto /plataforma/ia`.
  2. `cs fill --css 'input[name="api_key"]' --value ficticia-runpod-key-1234567890` (el primero de la página, el de "Nube (RunPod Serverless)").
  3. `cs fill --css 'input[name="endpoint_id"]' --value ep-ficticio-01` y `cs click --role button --name "Guardar credenciales"`.
  4. `cs snapshot` debe mostrar:
     - "llave …7890 · endpoint ep-ficticio-01" (el endpoint no se enmascara; una llave de menos de 20 caracteres sale solo como "llave …");
     - que la llave completa no aparece en la página;
     - `button "Activar" [disabled]`;
     - en el historial, `CREDENTIALS:CLOUD_RUNPOD`.
- **WhatsApp.**
  1. `cs goto /plataforma/whatsapp`. Antes de abrir el simulador, `cs snapshot --within "WhatsApp de <tenant 1>"` dice "Sin número de WhatsApp.".
  2. `cs click --within "WhatsApp de Hacienda Demo" --role button --name "Conectar número de Meta"`.
  3. Con `cs fill --within "WhatsApp de Hacienda Demo" --css 'input[name="<campo>"]' --value <ficticio>`, llena los cinco campos:
     - `phone_number_id` y `waba_id`;
     - `access_token`, de 20 caracteres o más;
     - `app_secret` y `verify_token`, de 16 o más (si no, "Revisa el campo: verify_token").
  4. `cs click --within "WhatsApp de Hacienda Demo" --role button --name "Guardar credenciales"`.
  5. `cs snapshot --within "WhatsApp de Hacienda Demo"` → "Cambiar credenciales", "token …XXXX · número …XXXX", "Sin probar" y "Probar conexión".
- **Lado del dato** (con `--as plataforma`; cada llamada gasta un código TOTP y puede esperar a la siguiente ventana de 30 s):
  - `cs api-get /platform/tenants --as plataforma --expr "d => d.map(t => [t.name, t.modules, t.max_renders_month])"` → Hacienda Demo sin `AMBIENTACION_IA` y con `30`, antes del paso 6.
  - `cs api-get /platform/ai --as plataforma --expr "d => d.providers.find(p => p.name === 'CLOUD_RUNPOD')"` → `credentials_hint: "llave …7890 · endpoint ep-ficticio-01"` y `tested: false`.
  - `T=$(cs api-get /platform/tenants --as plataforma --expr "d => d.find(t => t.name === 'Hacienda Demo').id")` y `cs api-get /platform/tenants/$T/whatsapp --as plataforma` → `credentials_hint: "token …XXXX · número …XXXX"`, `enabled: false`, `last_test_ok: null`.

## Gotchas

- **No alcanzable en verify:** el "Probar conexión" positivo de IA (los trabajos TEST van a la cola real y no hay ai-pipeline) y el de Meta (necesita credenciales reales). Por eso "Activar" solo se verifica deshabilitado.
- Guardar credenciales nuevas sube `credentials_version`, y cualquier prueba anterior deja de valer.
- Un `phone_number_id` repetido en otro salón da 409.
- El TOTP cambia cada 30 s: calcula el código justo antes de enviarlo. Un código no sirve dos veces en la misma ventana, y `login/totp` tiene límite de intentos.
- `cs module`, `cs login plataforma` y `--as plataforma` entran como el dueño con la clave de `.verify-run/platform.json` y anotan ahí la última ventana usada. Si falta la clave, fallan con "el dueño ya tiene TOTP y no hay secreto guardado" o "sin secreto TOTP del dueño".
- Nunca uses llaves reales aquí: los valores ficticios bastan para probar el enmascarado.
