# Propuesta en línea (B04) y acceso del anfitrión

Páginas públicas sin sesión: el cliente abre el enlace firmado de su propuesta, la revisa y la acepta (aparta la fecha 48 h); con el anticipo registrado, el anfitrión define su contraseña con un enlace de un solo uso y entra por /login.

## Sub-features

- `b04-ver` desglose, totales, esquema de pagos y renders con "Representación ilustrativa generada con IA".
- `b04-aceptar` casilla de términos + "Aceptar propuesta y apartar la fecha"; repetir no renueva el apartado.
- `b04-token` token alterado o vencido → mensaje de enlace inválido.
- `host-acceso` correo (si falta) + contraseña dos veces → "Crear mi acceso" → "Entrar"; el mismo enlace después ya no sirve.

## How to get to it (user POV)

- El enlace llega por WhatsApp con el PDF (A06 "Enviar por WhatsApp"); en la instancia se lee en la burbuja del documento en A03 o en el simulador.
- Acceso del anfitrión: nace al registrar el anticipo (lead WON) y lo reemite solo ADMIN con "Reenviar acceso" en A03. Si el envío por WhatsApp sale, el historial (A03 y el simulador) lo guarda enmascarado (`/anfitrion/acceso/•••`) y la respuesta trae `url: null`, así que **nadie lo puede abrir en la instancia**. Solo cuando el envío falla, A03 ofrece "Copiar enlace".

## Driving it with the built-in browser

Preconditions:

- Una cotización SENT (cotizador.md) y su enlace `/propuesta/<token>`.

- **Ver.** `navigate http://localhost:3011/propuesta/<token>` en una pestaña sin sesión: "Propuesta para <cliente>", folio y "Vigente hasta".
- **Enlace.** El de la burbuja del documento apunta a `http://localhost:3000/propuesta/<token>`: cambia el host a 3011 (lee la URL del último mensaje en `GET /api/v1/whatsapp/leads/<id>/conversation` y guárdala en un archivo, sin imprimirla).
- **Aceptar.** Marca los términos con un clic real (`form_input` sobre la casilla no habilita el botón: comprueba que "Aceptar propuesta…" ya no esté `disabled`) y clic "Aceptar propuesta y apartar la fecha": aviso de aceptada; `GET /api/v1/quotations/<id>` → `ACCEPTED`.
- **Anfitrión (orden obligatorio, justo después de `up`).** El canal SIMULADOR de un salón se crea la primera vez que alguien abre `/simulador-whatsapp`, y verify.sh no lo siembra. Por eso:
  1. **Antes de abrir el simulador**, en A06 toma una cotización SENT del seed, pulsa "Registrar aceptación del cliente" y registra el anticipo (formulario "Registrar pago", botón "Registrar"). El aviso al anfitrión falla sin canal (409 `NO_CHANNEL`) y queda en la bitácora.
  2. En A03 del lead, pulsa "Reenviar acceso" → "No salió por WhatsApp: copia el enlace…" y el botón "Copiar enlace". La URL completa viene en la respuesta de `POST /api/v1/leads/<id>/host-access/resend` (lee `url` con `read_network_requests`). Cada reenvío invalida el enlace anterior. **La `url` apunta a `http://localhost:3000`** (la URL pública de la web no se ajusta en verify): cambia el host a `localhost:3011` y conserva la ruta.
  3. Abre el enlace en una pestaña sin sesión: "Tu panel de anfitrión". Si el lead no tiene correo, llena "Tu correo" con un dominio real de ejemplo (`@example.com`; uno `.test` da "Revisa el campo: correo"). Escribe una contraseña de 10 o más caracteres dos veces y pulsa "Crear mi acceso" → "Listo. Entra con <correo>…" y el botón "Entrar".
  4. Comprueba: `POST /api/v1/auth/login` con ese correo da 200; reabrir el enlace muestra "El enlace ya se usó o venció. Pide uno nuevo a tu asesor."; otro "Reenviar acceso" da 409 (el anfitrión ya activó su cuenta).
- Después de eso ya puedes usar el simulador para el resto de las recetas (B04 incluido).

## Gotchas

- Compara contra `mockups-stitch/mockups/B04*/screen.png`; en colores manda `docs/IDENTIDAD_VISUAL.md`.
- Los enlaces fallidos cuentan por IP: 20 fallos en 5 min dan 429, **también a los enlaces buenos**, porque el límite se revisa antes de validar el token. Vive en memoria; reiniciar la API lo borra.
- La invitación del anfitrión vence en 7 días; el enlace de B04, en 45.
- Un token alterado muestra "Esta propuesta no existe o el enlace ya no es válido".
- Aceptar dos veces no renueva el apartado de 48 h.
