# RSVP por WhatsApp (C02, C03)

El invitado recibe la invitación (C02), confirma en 2 toques, [Confirmar asistencia] → [platillo], y recibe su pase QR con la ubicación (C03). Con varios pases llega un mensaje opcional para repartir platillos, que no cuenta como toque. "No podré asistir" lo marca como baja (PLAN_FASE3 §10 Sprint 11, Op §2.4, §2.5, §4 "< 3 clics").

## Sub-features

- `rsvp-2` toque 1 → botones de platillo (3 + "Más platillos", nunca lista, Q4); toque 2 → el pase (imagen "Familia · N pases · reparto · Mesa"), la ubicación del recinto y "Si tienes alguna alergia…".
- `rsvp-reparto` con N > 1: "Pedimos *Res* para los 4…" con botones `rsvp:mover:…`; cada toque mueve a una persona ("Anotado: 3 Res, 1 Vegano").
- `rsvp-no` "No podré asistir" → "Gracias por avisarnos…" y la fila queda `DECLINED`.
- `rsvp-pase` el pase de quien no tiene mesa dice "Mesa por asignar".

## How to get to it (user POV)

- El invitado, en WhatsApp: la plantilla `invitacion_evento` que manda B03 (ver [invitados-b03.md](invitados-b03.md)).
- En esta instancia, el teléfono es el simulador (`/simulador-whatsapp`): se escribe el teléfono del invitado y se tocan sus botones.

## Driving it with control-salon

Preconditions: [invitados-b03.md](invitados-b03.md) corrida hasta "Enviar" (invitaciones a 8155501001, 8155501002, 8155502001 y 8155502002). Para ver B01 cambiar sin recargar, abre antes el panel ([panel-b01.md](panel-b01.md), pasos 1 y 2) y no navegues hasta el final.

```bash
inv() { cs sim-read $1 --last 50 | grep -o 'rsvp:si:[0-9a-f-]*' | head -1 | cut -d: -f3; }
I=$(inv 8155501001); M=$(inv 8155501002); V=$(inv 8155502002)
```

1. **Familia López, 4 pases.**
   - Toque 1: `cs sim-send 8155501001 --reply-id rsvp:si:$I --reply-title "Confirmar asistencia"` → "¡Qué gusto! Elige el platillo:" con `[…:RES · Res] […:SALMON · Salmón] […:VEGANO · Vegano]` y "Más platillos:" con `[…:INFANTIL · Infantil]`.
   - Toque 2: `cs sim-send 8155501001 --reply-id rsvp:plato:$I:RES --reply-title Res` → "Familia López · 4 pases · Res ×4 · Mesa 8", "Salón Gran Imperial", "Si tienes alguna alergia…" y "Pedimos *Res* para los 4…".
   - Opcional: `cs sim-send 8155501001 --reply-id rsvp:mover:$I:VEGANO --reply-title Vegano` → "Anotado: 3 Res, 1 Vegano".
2. **Mateo Aréchiga, 1 pase y sin mesa.** `cs sim-send 8155501002 --reply-id rsvp:si:$M --reply-title "Confirmar asistencia"` y `cs sim-send 8155501002 --reply-id rsvp:plato:$M:SALMON --reply-title Salmón` → "Mateo Aréchiga · 1 pase · Salmón ×1 · Mesa por asignar", sin mensaje de reparto.
3. **Baja.** `cs sim-send 8155502002 --reply-id rsvp:no:$V --reply-title "No podré asistir"` → "Gracias por avisarnos. Si cambias de opinión, toca *Confirmar asistencia* en la invitación.".
4. **En pantalla.**
   - `cs goto /simulador-whatsapp`, `cs fill --label "Teléfono del cliente" --value 8155501002` y `cs wait-text "Mateo Aréchiga · 1 pase"`.
   - `cs click --text "¡Qué gusto! Elige el platillo:"` (sube el chat sin tocar botones) y `cs screenshot --path docs/capturas/sprint11/C02-C03-rsvp-simulador.png`.
   - `cs click --role img --name "Imagen enviada" --last` y `cs screenshot --path docs/capturas/sprint11/C03-pase.png`.
5. **Lado del dato.** `cs api-get /events/$(cat .verify-run/ev.txt)/guests --as mariana --expr "d => (d.items ?? d.guests ?? d).map(g => [g.first_name, g.rsvp_status, g.party_size])"` → López y Mateo `CONFIRMED`, Valeria `DECLINED`, Treviño `PENDING`.

Corrido el 21/11/2026: 2 toques por fila (López y Mateo), reparto "3 Res, 1 Vegano", Valeria declinó; el estado por API coincide.

## Gotchas

- Cuenta los toques: son exactamente dos `sim-send --reply-id` por invitado; el reparto es opcional y va después del pase.
- `sim-send` imprime en cuanto llega la primera respuesta; para ver el pase completo usa `sim-read <tel> --last 5`.
- El QR del pase lleva el token Ed25519 de esta base de demo (se recrea en cada `up`); el pie de foto y `sim-read` no traen enlaces firmados.
- Nunca hagas `cs click --text Salmón` en el simulador: la primera coincidencia es un botón y manda otro toque.
- Con `rsvp_deadline` vencida, todo toque contesta "La fecha para confirmar ya pasó…" y B01 lo lista en "Intentos después de la fecha límite".
