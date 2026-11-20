# Propuesta en línea (B04) y acceso del anfitrión

Páginas públicas sin sesión: el cliente abre el enlace firmado de su propuesta, la revisa y la acepta (aparta la fecha 48 h); con el anticipo registrado, el anfitrión define su contraseña con un enlace de un solo uso y entra por /login.

## Sub-features

- `b04-ver` desglose, totales, esquema de pagos y renders con "Representación ilustrativa generada con IA".
- `b04-aceptar` casilla de términos + "Aceptar propuesta y apartar la fecha"; repetir no renueva el apartado.
- `b04-token` token alterado o vencido → mensaje de enlace inválido.
- `host-acceso` correo (si falta) + contraseña dos veces → "Crear mi acceso" → "Entrar"; el mismo enlace después ya no sirve.

## How to get to it (user POV)

- El enlace llega por WhatsApp con el PDF (A06 "Enviar por WhatsApp"); en la instancia se lee en la burbuja del documento en A03 o en el simulador.
- Acceso del anfitrión: A03 "Reenviar acceso" (ADMIN) muestra el enlace cuando no sale por WhatsApp; si sale, el simulador lo muestra completo al cliente.

## Driving it with the built-in browser

Preconditions:

- Una cotización SENT (cotizador.md) y su enlace `/propuesta/<token>`.

- **Ver.** `navigate http://localhost:3011/propuesta/<token>` en una pestaña sin sesión: "Propuesta para <cliente>", folio y "Vigente hasta".
- **Aceptar.** Marca los términos y clic "Aceptar propuesta y apartar la fecha": aviso de aceptada; `GET /api/v1/quotations/<id>` → `ACCEPTED`.
- **Anfitrión.** Tras "Registrar anticipo" en A06, abre `/anfitrion/acceso/<token>`: "Tu panel de anfitrión"; contraseña de 10 o más; "Crear mi acceso" → "Entrar". El login con ese correo da 200; reabrir el enlace da "El enlace ya se usó o venció".

## Gotchas

- Compara contra `mockups-stitch/mockups/B04*/screen.png`; en colores manda `docs/IDENTIDAD_VISUAL.md`.
- Los enlaces fallidos cuentan por IP: muchos tokens malos seguidos dan 429.
