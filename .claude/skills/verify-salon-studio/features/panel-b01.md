# Panel del evento (B01)

El panel del anfitrión cuenta personas confirmadas, bajas y pendientes, y los platillos elegidos. Consulta cada 5 s: cambia al confirmar un invitado, sin recargar (PLAN_FASE3 §10 Sprint 11, Op §3.3).

## Sub-features

- `b01-contadores` "Confirmados" (de el aforo), "No asistirán" y "Pendientes", en personas (una fila de 4 pases cuenta 4).
- `b01-menu` "Elección de menú banquete" con cada platillo, su número y su porcentaje.
- `b01-resumen` "Invitaciones enviadas" (N de M filas), "Personas sin mesa", "Filas con alergias" y "Filas con silla para bebé".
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

Corrido el 21/11/2026: 0 → 4 → 5 confirmados y 9 → 5 → 3 pendientes con la pestaña quieta en B01.

## Gotchas

- `--within "Confirmaciones (RSVP)"` no sirve: la región toma su nombre del heading (`aria-labelledby`). Recorta el `snapshot` con `sed` como en el paso 4.
- Justo después de un clic en "Panel del evento", `wait-text "Confirmados"` puede pasar antes de navegar; usa `cs wait-settle`.
- El refresco es cada 5 s: espera unos segundos tras el último toque antes del snapshot.
- Los porcentajes de platillos son sobre las elecciones, no sobre el aforo.
