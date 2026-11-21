# Eventos, invitados y RSVP (Sprint 11: B03, B01, C02-C04)

Un evento confirmado recibe su lista de invitados en B03 (.xlsx con nombre, teléfono, grupo, mesa y pases), manda las invitaciones por WhatsApp (plantilla `invitacion_evento`) y cada invitado confirma en 2 toques: [Confirmar asistencia] → [platillo] → pase QR con la ubicación. B01 cuenta personas y cambia sin recargar (consulta cada 5 s).

## Sub-features

- `b03-import` el .xlsx es todo o nada: con una fila mala no se guarda nada y se listan los errores por fila.
- `b03-send` "Enviar invitaciones por WhatsApp" manda la plantilla a las filas que faltan (un lote que no cabe en el cupo se rechaza completo con cuántas faltan).
- `rsvp-2` el invitado confirma en 2 toques y recibe el pase (imagen con "Familia · N pases · reparto · Mesa") y la ubicación.
- `rsvp-reparto` con N > 1 llega el mensaje opcional "Pedimos *X* para los N"; cada toque mueve a una persona ("Anotado: 3 Res, 1 Vegano").
- `b01-live` B01 suma los pases confirmados y los platillos sin recargar.
- `dudas` "¿En qué mesa me toca?" contesta la mesa (o "Aún no tienes mesa asignada"); una alergia contesta "Anoté: …".

## How to get to it (user POV)

- Menú lateral → "Eventos" (`/eventos`) → tarjeta del evento → "Invitados" (B03) o "Panel del evento" (B01).
- El anfitrión (HOST) entra directo a `/eventos` y solo ve su evento.

## Driving it with control-salon

Preconditions: `cs login mariana`; los datos del evento con platillos (sin ellos el envío responde `EVENT_DETAILS_INCOMPLETE`):

```bash
EV=$(cs api-get /events --as mariana --expr "d => d[1].id")
cs api-post /events/$EV/details --as mariana --method PUT --json '{"host_names":"Lucía y Rodrigo","menu_options":[{"code":"RES","name":"Medallón de Res al Oporto","button":"Res"},{"code":"SALMON","name":"Salmón Glaseado Cítrico","button":"Salmón"},{"code":"VEGANO","name":"Risotto Silvestre Vegano","button":"Vegano"},{"code":"INFANTIL","name":"Menú Infantil Especial","button":"Infantil"}],"dress_code":"Etiqueta rigurosa","rsvp_deadline":"2030-01-01"}'
```

1. `cs goto /simulador-whatsapp` (crea el canal simulado; el envío también lo crea).
2. `cs goto /eventos/$EV/invitados` y `cs upload --label "Importar Excel (.xlsx)" --file apps/web/e2e/fixtures/invitados-rsvp.xlsx` → "Se importaron 2 filas".
3. `cs click --role button --name "Enviar invitaciones por WhatsApp"` → "Se están enviando 2 invitaciones por WhatsApp."
4. `cs sim-read 8155501001` → `invitacion_evento: Lucía y Rodrigo | … | 4` con `[rsvp:si:<id> · Confirmar asistencia]`.
5. Toque 1: `cs sim-send 8155501001 --reply-id rsvp:si:<id> --reply-title "Confirmar asistencia"` → botones `[rsvp:plato:<id>:RES · Res] …` (3 + 1, nunca lista).
6. Toque 2: `cs sim-send 8155501001 --reply-id rsvp:plato:<id>:RES --reply-title Res` → "Familia López · 4 pases · Res ×4 · Mesa 8", la ubicación y "Pedimos *Res* para los 4".
7. `cs goto /eventos/$EV` y `cs wait-text "Confirmados"`; `cs snapshot` muestra Confirmados 4 y Medallón de Res al Oporto 4.
8. `cs sim-send 8155501001 "¿En qué mesa me toca?"` → "Te toca la mesa 8.".

Evidence: `cs screenshot --path .verify-run/evidencia/sprint11/<paso>.png` en B03, el simulador con el pase y B01.

## Gotchas

- El token del pase va dentro del QR de la imagen; `sim-read` solo imprime el pie de foto, nunca el enlace firmado de la imagen.
- Sin `rsvp_deadline` no hay fecha límite. Con una fecha pasada, todo toque responde "La fecha para confirmar ya pasó…" y B01 lo lista en "Intentos después de la fecha límite".
