# Panel del evento (B01)

El panel del anfitrión cuenta personas confirmadas, bajas y pendientes, y los platillos elegidos. Consulta cada 5 s: cambia al confirmar un invitado, sin recargar (PLAN_FASE3 §10 Sprint 11, Op §3.3).

## Sub-features

- `b01-contadores` "Confirmados" (de el aforo), "No asistirán" y "Pendientes", en personas (una fila de 4 pases cuenta 4).
- `b01-menu` "Elección de menú banquete" con cada platillo, su número y su porcentaje.
- `b01-resumen` "Invitaciones enviadas" (N de M filas), "Personas sin mesa", "Filas con alergias" y "Filas con silla para bebé".
- `b01-sin-pase` (Q25) la región "Sin pase enviado" lista las filas confirmadas cuyo pase no salió por WhatsApp (sin teléfono o con el límite del plan), cada una con "Reenviar pase a <fila>". Al salir el pase, la fila desaparece.
- `b01-llegadas` "Llegadas": personas que entraron, las últimas 5 filas y el aviso "Entraron más personas que pases". Sale desde la primera entrada ([recepcion-d01-d03.md](recepcion-d01-d03.md)).
- `b01-vivo` los números cambian sin recargar cuando un invitado confirma por WhatsApp.

## How to get to it (user POV)

- Menú lateral → "Eventos" (`/eventos`) → "Panel del evento" en la tarjeta (`/eventos/<id>`).
- El anfitrión (HOST) llega igual, solo con su evento.

## Driving it with control-salon

Preconditions: [invitados-b03.md](invitados-b03.md) corrida hasta "Enviar" (9 personas en 4 filas, todas pendientes).

1. `cs goto /eventos` y `cs click --role link --name "Panel del evento" --last`.
2. `cs wait-settle` → `quieto en /eventos/<id>`. En `cs snapshot`, la región "Confirmaciones (RSVP)": Confirmados 0, No asistirán 0, Pendientes 9, "Invitaciones enviadas 4 de 4 filas", "Personas sin mesa 2".
3. **Sin recargar.** Deja la pestaña aquí y corre los toques de [rsvp-whatsapp.md](rsvp-whatsapp.md) con `cs sim-send` (van por la API, no mueven la pestaña).
4. Sin `cs goto` ni `cs reload`: `cs snapshot | sed -n '/region "Confirmaciones/,/Personas sin mesa/p'`.
   - Tras el toque 2 de López: Confirmados 4, Pendientes 5, Medallón de Res al Oporto 4 (100%).
   - Tras el reparto, Mateo y la baja de Valeria: Confirmados 5, No asistirán 1, Pendientes 3; Res 3 (60%), Salmón 1 (20%), Vegano 1 (20%).
5. `cs url` sigue en `/eventos/<id>` y `cs screenshot --path docs/capturas/sprint11/B01-contadores.png`.
6. **Lado del dato.** Los mismos números por API: `cs api-get /events/$(cat .verify-run/ev.txt)/guests --as mariana --expr "d => (d.items ?? d.guests ?? d).map(g => [g.first_name, g.rsvp_status, g.party_size])"`.

7. **Sin pase enviado (Q25).** Con el límite del plan en lo ya usado (el dueño, `--as plataforma`):
   - `TID=$(cs api-get /platform/tenants --as plataforma --expr "d => d.find(t => t.name.startsWith('Salón Studio')).id")` y `USED=$(cs api-get /platform/tenants --as plataforma --expr "d => d.find(t => t.id === '$TID').usage_month.WHATSAPP_MESSAGE")`.
   - `cs api-post /platform/tenants/$TID --as plataforma --method PATCH --json "{\"max_whatsapp_month\": $USED}"`.
   - En B03: `cs click --role button --name "Editar a Lic. Valeria Lozano"`, `cs select --label "Platillo de la fila" --value "Medallón de Res al Oporto"`, `cs click --role button --name "Confirmar asistencia"` y `cs wait-text "se llegó al límite de mensajes del plan"`.
   - `cs goto /eventos/<id>`, `cs wait-settle` y `cs snapshot | sed -n '/region "Sin pase enviado"/,/button "Reenviar/p'` → "Lic. Valeria Lozano · 1 pase" con el botón "Reenviar pase a Lic. Valeria Lozano".
   - Ese botón con el límite todavía puesto → `cs wait-text "Llegaste al límite"`.
   - Quita el límite (`--json '{"max_whatsapp_month": null}'`), vuelve a tocar el botón y, unos segundos después, `cs snapshot | grep -c 'region "Sin pase enviado"'` → 0. `cs sim-read 8155502002 --last 1` → `pase_listo: Lic. Valeria Lozano · 1 pase · Res ×1 · Mesa por asignar`.
   - Lado del dato: `cs api-get /events/<id>/rsvp-summary --as mariana --expr "d => d.without_pass.length"` → 0.

Corrido el 22/11/2026 (Q25): la fila sin cupo salió en "Sin pase enviado", el reenvío con el límite dio "Llegaste al límite…" y, sin límite, el pase salió y la región desapareció. Capturas: `.verify-run/evidencia/q25/b01-sin-pase-enviado.png`, `b03-sin-cupo.png` y `b03-confirmada-con-pase.png`.

Corrido el 21/11/2026: 0 → 4 → 5 confirmados y 9 → 5 → 3 pendientes con la pestaña quieta en B01.

## Gotchas

- `--within "Confirmaciones (RSVP)"` no sirve: la región toma su nombre del heading (`aria-labelledby`). Recorta el `snapshot` con `sed` como en el paso 4.
- Justo después de un clic en "Panel del evento", `wait-text "Confirmados"` puede pasar antes de navegar; usa `cs wait-settle`.
- El refresco es cada 5 s: espera unos segundos tras el último toque antes del snapshot.
- Los porcentajes de platillos son sobre las elecciones, no sobre el aforo.
- Devuelve siempre el límite del plan a `null` al terminar: con el límite puesto, las demás recetas de WhatsApp dan QUOTA_EXCEEDED.
- Una fila sin teléfono también sale en "Sin pase enviado", pero "Reenviar pase" responde "La fila no tiene teléfono de WhatsApp" (la importación siempre pide teléfono; pendiente de MrM en DECISIONES).
