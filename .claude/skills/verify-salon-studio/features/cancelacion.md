# Cancelación con reembolso (P-42)

Solo ADMIN y solo antes de la fecha del evento. La política de Reglas de Negocio da el porcentaje según los días de anticipación.

## Driving it with control-salon

Preconditions: `cs login mariana` y `cs goto /simulador-whatsapp` (crea el canal; sin él, A10 avisa que el mensaje no le llegó al anfitrión).

1. `F=$(cs api-get /events --as mariana --expr "d => d.find(e => e.title.startsWith('Fernanda')).id")` y `cs goto /eventos/$F/cierre`.
2. `cs click --role button --name "Cancelar evento"` y `cs wait-text "Días de anticipación"`. El diálogo muestra días, pagado, porcentaje y reembolso.
3. `cs fill --label "Motivo de la cancelación" --value "…"` y `cs click --css "dialog[open] button[type=submit]"` → `cs wait-text "Evento cancelado y fecha liberada"`.
4. **Aviso.** `cs sim-read 8182490000 --last 1` → `aviso_cancelacion: Fernanda Garza | … | Tu reembolso es de $… MXN, el 50 % de lo pagado.`
5. **Fecha libre.** En `/calendario`, el mes del evento: el título sale tachado y el recinto dice "Disponible".
6. **Reembolso.** Enlace "Registrar el reembolso en la cotización" → formulario "Registrar reembolso" con el monto completo → `cs click --role button --name Registrar --exact`. "Por reembolsar" queda en $0.00.
7. **Solo lectura.** `/eventos/$F` y `/eventos/$F/invitados` avisan "Evento cancelado" y no tienen acciones.
8. **Permisos.** `cs login carlos`: A10 no muestra "Cancelar evento" y `cs api-post /events/<id>/cancel --as carlos --json '{"reason":"x"}'` → 403.

Corrido el 22/12/2026: 60 días, 50 % de $133,966.08 = $66,983.04. Capturas en `docs/capturas/sprint11b/`.
