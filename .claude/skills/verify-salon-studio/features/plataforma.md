# Plataforma (dueño del SaaS)

Solo entra el PLATFORM_OWNER `plataforma@salon-studio.example`. Cualquier otro rol que abra `/plataforma` termina en `/dashboard`. Mientras no active TOTP, el panel muestra la configuración de TOTP en vez de su contenido, y la API responde 403 `TOTP_SETUP_REQUIRED`.

## Sub-features

- `pl-tenants` `/plataforma`, "Salones y planes": "Nuevo salón" y "Editar <tenant>" con módulos y límites ("Renders al mes", "Mensajes WhatsApp al mes", "Usuarios", "Recintos"). Un módulo quitado le aparece al salón con candado ("Disponible en tu plan").
- `pl-ia` `/plataforma/ia`, "Procesamiento IA": "Guardar credenciales" de RunPod (la llave nunca se muestra completa), "Probar conexión", "Activar" (deshabilitado sin una prueba aprobada), respaldo, modelo del bot e historial.
- `pl-whatsapp` `/plataforma/whatsapp`: tarjeta "WhatsApp de <tenant>" con "Conectar número de Meta" / "Cambiar credenciales" y "Probar conexión", más la tabla "Cola de fallidos".

## How to get to it (user POV)

- Login con la cuenta del dueño → `/plataforma`, con el nav "Plataforma".

## Driving it with the built-in browser

Preconditions: activa el TOTP del dueño con la receta de [acceso.md](acceso.md) (`acc-totp-alta`). Hay que hacerlo en cada `up`, porque el seed no trae un secreto TOTP.

- **Tenants.** En la fila "Hacienda Demo", "Editar Hacienda Demo": desmarca "Ambientación IA" (checkbox `AMBIENTACION_IA`), pon "Renders al mes" en 30 y pulsa "Guardar". Los 4 campos de límites no tienen nombre accesible: "Renders al mes" es el primer `textbox type=number` del formulario. La fila muestra "0 / 30". Como `admin@hacienda-demo.example`, `/recintos` muestra el candado.
- **IA.** En el article "Nube (RunPod Serverless)", llena "API key de RunPod" y "Endpoint ID" con valores ficticios y pulsa "Guardar credenciales". Se ve "llave …XXXX · endpoint <endpoint completo>" (el endpoint no se enmascara; una llave de menos de 20 caracteres sale solo como "llave …"), la llave completa no aparece en la página y "Activar" sigue deshabilitado (su nombre accesible es el `title` "Primero pasa la prueba de conexión"). Los dos campos no tienen nombre accesible: son el `textbox type=password` y el siguiente. El historial muestra `CREDENTIALS:CLOUD_RUNPOD`.
- **WhatsApp.** La tarjeta se titula con el nombre del tenant ("Hacienda Demo"); hay un "Conectar número de Meta" por tarjeta, en el orden de los tenants. Llena los 5 campos con valores ficticios (Token de acceso ≥ 20 caracteres; App Secret y Verify token ≥ 16; si no, "Revisa el campo: verify_token") y pulsa "Guardar credenciales". La tarjeta muestra "Cambiar credenciales", "token …XXXX · número …XXXX", "Sin probar" y "Probar conexión". Antes de abrir el simulador, el tenant 1 dice "Sin número de WhatsApp.".
- **Lado del dato.** `GET /api/v1/platform/tenants`, `GET /api/v1/platform/ai` y `GET /api/v1/platform/tenants/{id}/whatsapp`, con el token del dueño que da `POST /api/v1/auth/login/totp`.

## Gotchas

- **No alcanzable en verify:** el "Probar conexión" positivo de IA (los trabajos TEST van a la cola real y no hay ai-pipeline) y el de Meta (necesita credenciales reales). Por eso "Activar" solo se verifica deshabilitado.
- Guardar credenciales nuevas sube `credentials_version`, y cualquier prueba anterior deja de valer.
- Un `phone_number_id` repetido en otro salón da 409.
- El TOTP cambia cada 30 s: calcula el código justo antes de enviarlo. `login/totp` tiene límite de intentos.
- Nunca uses llaves reales aquí: los valores ficticios bastan para probar el enmascarado.
