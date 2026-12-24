# Croquis de mesas (B02)

El plano está a la escala del recinto (Operativo §2.4; SRS §6 Fase 4). Se guarda solo medio segundo después de cada cambio.

## How to get to it (user POV)

- Panel del evento (`/eventos/<id>`) → "Croquis de mesas", o la misma liga en la tarjeta de `/eventos`. El HOST también entra.

## Driving it with control-salon

Preconditions: `cs login mariana` y un evento confirmado con invitados ([cierre-a10.md](cierre-a10.md), Preconditions; importa como en [invitados-b03.md](invitados-b03.md)). `E` es su id.

1. `cs goto /eventos/$E/croquis` → `cs wait-text "Croquis"`. Si el Excel traía mesas, dice "todavía no está en el plano" con el botón "Colocarla" (o "Colocarlas").
2. `cs click --role button --name "Agregar: Pista de baile"` y `cs click --role button --name "Agregar mesa: Redonda"` → `cs wait-text "Todo guardado"`.
3. `cs click --role button --name "Asignar automáticamente por grupo"` → `cs wait-text "Se sentó"`.
4. **Lado del dato.** `cs api-get /events/$E/layout --as mariana --expr "d => [d.version, d.tables.map(t => [t.number, t.seated, t.seats])]"`.
5. **Conflicto.** Con la pantalla abierta, guarda por la API la misma versión (`cs api-post /events/$E/layout --as mariana --method PUT --json …`) y agrega otra mesa en pantalla → `cs wait-text "Alguien más cambió el croquis"`.

Arrastrar no se puede con `cs`: lo cubre `apps/web/e2e/sprint12.spec.ts` (mueve una mesa, sale el aviso de pasillo y se deshace). También cubre el reintento sin red y a dos personas editando a la vez.

## Gotchas

- Jardín Principal no tiene largo ni ancho en el seed: su croquis pide capturarlos. Usa Salón Gran Imperial.
- El plano es un `<canvas>`: `cs snapshot` no lo ve. Las piezas se leen en "Ver la ficha de" y en los contadores.
