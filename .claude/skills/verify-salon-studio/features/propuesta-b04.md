# Propuesta en línea (B04) y acceso del anfitrión

Páginas públicas sin sesión: el cliente abre el enlace firmado de su propuesta, la revisa y la acepta (aparta la fecha 48 h); con el anticipo registrado, el anfitrión define su contraseña con un enlace de un solo uso y entra por /login.

## Sub-features

- `b04-ver` desglose, totales, esquema de pagos y renders con "Representación ilustrativa generada con IA".
- `b04-aceptar` casilla de términos + "Aceptar propuesta y apartar la fecha"; repetir no renueva el apartado.
- `b04-token` token alterado o vencido → mensaje de enlace inválido.
- `host-acceso` correo (si falta) + contraseña dos veces → "Crear mi acceso" → "Entrar"; el mismo enlace después ya no sirve.

## How to get to it (user POV)

- El enlace llega por WhatsApp con el PDF (A06 "Enviar por WhatsApp"); en la instancia se lee en la burbuja del documento en A03 o en el simulador.
- Acceso del anfitrión: nace al registrar el anticipo (lead WON) y lo reemite solo ADMIN con "Reenviar acceso" en A03. Si el envío por WhatsApp sale, el historial del lead (A03 y `GET /whatsapp/leads/<id>/conversation`) lo guarda enmascarado (`/anfitrion/acceso/•••`) y la respuesta trae `url: null`; la bandeja del simulador sí guarda el enlace completo, así que `cs open-link <tel> anfitrion` lo abre. Cuando el envío falla, A03 ofrece "Copiar enlace" y la respuesta trae la `url`.

## Driving it with control-salon

Preconditions:

- Una cotización SENT mandada por WhatsApp a un teléfono del simulador, `$TEL` (cotizador.md, pasos Enviar y WhatsApp).

- **Ver.** `cs open-link $TEL propuesta` → `en /propuesta/••• (sin sesión) · …`. Abre el último enlace de B04 que recibió ese teléfono, ya con el host 3011 y sin imprimirlo. Luego `cs snapshot` → "Propuesta para <cliente>", folio y "Vigente hasta". Para la evidencia, `cs screenshot --path .verify-run/evidencia/b04/ver.png` (la captura tapa el enlace).
- **Token malo.** `cs goto /propuesta/token-alterado-123` y `cs wait-text "Esta propuesta no existe o el enlace ya no es válido"`.
- **Aceptar.**
  1. `cs open-link $TEL propuesta` y `cs check --label "Acepto los términos"`. Es un clic real: en el navegador integrado, `form_input` sobre la casilla no habilitaba el botón.
  2. `cs snapshot` → el botón "Aceptar propuesta y apartar la fecha" ya no sale `[disabled]`.
  3. `cs click --role button --name "Aceptar propuesta y apartar la fecha"`, `cs wait-settle` y `cs snapshot` → "Propuesta aceptada".
  4. `cs login mariana` y luego `cs api-get /quotations/<id> --expr "d => d.status"` → `ACCEPTED`.
- **Fecha tomada por otro.** Con una cotización SENT cuya fecha y recinto ya apartó otro lead (el guion C01 aparta Salón Gran Imperial el 20/03/2027, la de `COT-0001`):
  1. `cs open-link $TEL propuesta` (o el enlace de `COT-0001`) → el aviso "La fecha ya no está disponible: otra persona la apartó antes. Tu asesor te contactará…". No sale la casilla ni el botón de aceptar, y el pie no dice "Por aceptar".
  2. `cs login mariana`, `cs goto /crm/<lead>` y `cs snapshot --within "Cotizaciones vinculadas"` → el aviso "La fecha ya no está disponible: la tiene otro prospecto…" en esa cotización.
  3. `cs api-get "/quotations?lead_id=<lead>" --expr "d => d.map(q => [q.quote_number, q.status, q.date_held_by_other])"` → `true` en la misma cotización. Si el cliente acepta desde una página abierta antes, la API guarda la aceptación sin apartar (200, `date_held_by_other: true`) y lo anota en la bitácora.
- **Anfitrión (orden obligatorio, justo después de `up`).** El canal SIMULADOR de un salón se crea la primera vez que alguien abre `/simulador-whatsapp`, y verify.sh no lo siembra. Por eso:
  1. **Antes de abrir el simulador y antes de cualquier `cs sim-send`:**
     - `cs login mariana`, luego `cs goto /cotizador` y abre una cotización SENT del seed.
     - `cs click --role button --name "Registrar aceptación del cliente"`.
     - `cs click --within "Registrar pago" --role button --name Registrar --exact`.
     - El aviso al anfitrión falla sin canal (409 `NO_CHANNEL`) y queda en la bitácora: `cs api-get /crm/leads/<lead>/activity`.
  2. `cs goto /crm/<lead>`, `cs click --role button --name "Reenviar acceso"` y `cs wait-text "No salió por WhatsApp"` → aparece el botón "Copiar enlace". Cada reenvío invalida el enlace anterior.
  3. Abre un enlace nuevo sin sesión: `cs api-post /leads/<lead>/host-access/resend --open "d => d.url"` → `200 · abierto /anfitrion/acceso/••• (sin sesión)`. Reemite el enlace (el de "Copiar enlace" deja de servir) y lo abre en 3011 sin imprimirlo.
  4. En esa página:
     - Sale "Tu panel de anfitrión".
     - Si el lead no tiene correo, `cs fill --label "Tu correo" --value anfitrion-<hora>@example.com`. Un dominio `.test` da "Revisa el campo: correo".
     - Escribe una contraseña de prueba de 10 o más caracteres, generada en la corrida (`PW="Pv$(openssl rand -hex 8)"`), con `cs fill --label "Contraseña (mínimo 10 caracteres)" --value "$PW"` y `cs fill --label "Repite la contraseña" --value "$PW"`. Pulsa `cs click --role button --name "Crear mi acceso"` → "Listo. Entra con <correo>…" y el link "Entrar". El transcript tapa el valor.
     - `cs reload` y `cs wait-text "El enlace ya se usó o venció"`: el mismo enlace ya no sirve. Hazlo antes del login, que cambia de página.
     - Después, `cs login host --email <correo> --password "$PW"` debe dar `sesión de host · /dashboard`. La contraseña queda en `.verify-run/host.json`, que no entra en git.
     - Otro "Reenviar acceso" da 409, porque el anfitrión ya activó su cuenta: `cs api-post /leads/<lead>/host-access/resend` → `409 …`.
- Después de eso ya puedes usar el simulador para el resto de las recetas (B04 incluido). Con canal, el anticipo manda el acceso por WhatsApp y `cs open-link <tel del lead> anfitrion` lo abre desde la bandeja del simulador.
- Los leads de `COT-0002` y `COT-0003` del seed ya son WON y su anfitrión no activó cuenta: sirven para repetir los pasos 3 y 4 sin registrar otro anticipo.

## Gotchas

- Compara contra `mockups-stitch/mockups/B04*/screen.png`; en colores manda `docs/IDENTIDAD_VISUAL.md`.
- `open-link` borra las cookies antes de abrir el enlace: después, vuelve a entrar con `cs login mariana` para las lecturas por la web. `cs api-*` no depende de la sesión del navegador.
- Los enlaces fallidos cuentan por IP: 20 fallos en 5 min dan 429, **también a los enlaces buenos**, porque el límite se revisa antes de validar el token. Vive en memoria; reiniciar la API lo borra. No repitas el paso del token malo en un ciclo.
- La invitación del anfitrión vence en 7 días; el enlace de B04, en 45.
- Un token alterado muestra "Esta propuesta no existe o el enlace ya no es válido".
- Aceptar dos veces no renueva el apartado de 48 h.
