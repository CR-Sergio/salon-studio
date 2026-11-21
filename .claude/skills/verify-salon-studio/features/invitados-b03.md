# Lista de invitados (B03)

El salón (o el anfitrión) importa la lista de un evento confirmado desde un .xlsx con nombre, teléfono, grupo, mesa y pases, y manda las invitaciones por WhatsApp con la plantilla `invitacion_evento`. La importación es todo o nada: con una fila mala no se guarda ninguna (PLAN_FASE3 §10 Sprint 11, Op §2.4).

## Sub-features

- `b03-errores` un archivo con filas malas muestra "El archivo tiene errores; no se guardó nada" y la región "Errores del archivo" con cada fila ("Fila 3 · teléfono: teléfono no válido", "Fila 4 · teléfono: teléfono repetido en el archivo", "Fila 4 · mesa: mesa no válida", "Fila 4 · pases: pases de 1 a 20").
- `b03-import` un archivo bueno: "Se importaron N filas." y la tabla con grupo, pases, mesa ("Sin asignar" si no trae) y "Sin enviar". Importar otro archivo agrega filas.
- `b03-send` "Enviar invitaciones por WhatsApp" manda la plantilla a las filas sin enviar → "Se están enviando N invitaciones…". La columna WhatsApp pasa a "Enviada" y, cuando el invitado contesta, a "Respondida".
- `b03-filtros` "Confirmado (n)", "Pendiente (n)", "No asiste (n)", los grupos, "Con alergias (n)", "Silla para bebé (n)" y "Sin mesa asignada (n)".

## How to get to it (user POV)

- Menú lateral → "Eventos" (`/eventos`) → en la tarjeta del evento, "Invitados" (`/eventos/<id>/invitados`).
- El anfitrión (HOST) entra a `/eventos` y solo ve su evento.

## Driving it with control-salon

Preconditions:

- `cs login mariana`.
- El evento demo futuro y sus datos (sin platillos el envío responde `EVENT_DETAILS_INCOMPLETE`):

```bash
EV=$(cs api-get /events --as mariana --expr "d => d.find(e => e.title.startsWith('Lucía Canales')).id"); echo $EV > .verify-run/ev.txt
cs api-post /events/$EV/details --as mariana --method PUT --json '{"host_names":"Lucía y Andrés","menu_options":[{"code":"RES","name":"Medallón de Res al Oporto","button":"Res"},{"code":"SALMON","name":"Salmón Glaseado Cítrico","button":"Salmón"},{"code":"VEGANO","name":"Risotto Silvestre Vegano","button":"Vegano"},{"code":"INFANTIL","name":"Menú Infantil Especial","button":"Infantil"}],"dress_code":"Etiqueta rigurosa","parking":"Valet parking en la entrada principal","reception_time":"19:00","rsvp_deadline":"2026-12-05"}' --expr "d => Object.keys(d)"
cs goto /simulador-whatsapp   # crea el canal simulado del salón
```

1. `cs goto /eventos`, `cs click --role link --name Invitados --last` (la segunda tarjeta es Lucía Canales & Andrés Clariond) y `cs wait-text "Lista de Invitados"`.
2. **Errores.** `cs upload --label "Importar Excel (.xlsx)" --file apps/web/e2e/fixtures/invitados-b03-errores.xlsx` y `cs wait-text "Fila 3"`. En `cs snapshot`: el alert, la región "Errores del archivo" con las 4 líneas y "Todos (0)".
3. **Importar.** `cs upload --label "Importar Excel (.xlsx)" --file apps/web/e2e/fixtures/invitados-rsvp.xlsx` → `cs wait-text "Se importaron"`. Luego `--file apps/web/e2e/fixtures/invitados-b03.xlsx` → otras 2 filas.
4. `cs click --text "Familia Treviño" --exact` (baja la página hasta la tabla) y `cs screenshot --path docs/capturas/sprint11/B03-importacion-filas.png` → "Mostrando 4 de 4 filas (9 personas)", con Familia López (4 pases, Mesa 8) y Mateo Aréchiga sin mesa.
5. **Enviar.** `cs click --role button --name "Enviar invitaciones por WhatsApp"` y `cs wait-text "Se están enviando"`.
6. **Lado del dato.**
   - `cs api-get /events/$EV/guests --as mariana --expr "d => (d.items ?? d.guests ?? d).map(g => [g.first_name, g.party_size, g.table_number, g.rsvp_status])"` → 4 filas en `PENDING`, López con mesa 8.
   - `cs sim-read 8155501001` → `invitacion_evento: Lucía y Andrés | Boda | 12/12/2026 | Salón Gran Imperial | 05/12/2026 | 4` con `[rsvp:si:<id> · Confirmar asistencia]` y `[rsvp:no:<id> · No podré asistir]`.

Corrido el 21/11/2026: los 4 errores de fila, "Se importaron 2 filas" dos veces, 4 invitaciones enviadas. Capturas: `docs/capturas/sprint11/B03-importacion.png` y `B03-importacion-filas.png`.

## Gotchas

- El archivo malo no guarda nada: "Todos (0)" sigue en cero después del paso 2.
- `cs screenshot` solo toma lo visible del `<main>` con scroll propio: para la tabla, primero haz clic en el texto de una fila.
- Los teléfonos de los fixtures son de prueba (`815550…`); la tabla de B03 los muestra completos porque es la lista del propio salón.
- Las invitaciones salen después de responder (202): `sim-read` puede tardar un par de segundos en verlas.
- Un lote que no cabe en el cupo del plan se rechaza completo con cuántas faltan (Q7).
