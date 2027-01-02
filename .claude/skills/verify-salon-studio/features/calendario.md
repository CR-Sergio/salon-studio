# Calendario (A04)

"Disponibilidad de salones" muestra un mes, recinto por recinto. En cada día puede haber tres cosas:
- un evento confirmado: chip azul con el título;
- un apartado de 48 h vigente: chip ámbar con el nombre del lead;
- una cita con recinto: chip rosa, `Cita HH:MM`.

Pueden usarlo ADMIN y SALES.

## Sub-features

- `cal-vistas`: "Vista salones" (tabla por recinto, la de inicio) y "Vista mes" (grid "Mes de <mes>").
- `cal-detalle`: clic en un chip o en una celda abre el panel "Detalle del día", con una tarjeta por recinto que dice Confirmado, Apartado tentativo o Disponible.
- `cal-apartado`: la tarjeta de un apartado muestra:
  - "Faltan N h para expirar";
  - el anticipo (el % de las reglas), si la cotización tiene total;
  - "Registrar anticipo y confirmar" (link a A06), solo con total > 0;
  - el ejecutivo a cargo.
- `cal-cotizar`: un apartado sin total muestra "Sin cotización todavía" y el botón "Cotizar", que abre A06 de la cotización existente o crea una con el lead, la fecha y el recinto.
- `cal-liberar`: "Liberar fecha" libera el apartado y el día queda Disponible.

## How to get to it (user POV)

- Menú lateral → "Calendario" (`/calendario`).
- Crean apartados: A06 al apartar una fecha, y el simulador con el guion C01.

## Driving it with control-salon

Precondición: un apartado vigente.
- **Camino de usuario:** el guion C01 del simulador (ver [simulador-whatsapp.md](simulador-whatsapp.md)), que aparta Salón Gran Imperial el 20/03/2027.
- **Por API, como Mariana:**
  1. `cs api-post /crm/leads --json '{…}'`, con el cuerpo de alta de lead del core-api (nombre y teléfono).
  2. `QID=$(cs api-post /quotations --json "{\"lead_id\":\"$LID\"}" --expr "d => d.id")`.
  3. `cs api-post /quotations/$QID --method PATCH --json '{"event_date":"2027-03-20","location_id":"<id del recinto>"}'`. El id sale de `cs api-get /locations --expr "d => (d.items ?? d).map(l => [l.id, l.name])"`.
  4. `cs api-post /quotations/$QID/hold`.

Pasos (`cs login mariana`):
- **Ver.**
  1. `cs goto /calendario` y `cs wait-text "Disponibilidad de salones"`.
  2. Repite `cs click --role button --name "Mes siguiente"` hasta que `cs snapshot` muestre la tabla "Disponibilidad por recinto, marzo 2027". El chip es un botón con el nombre completo del lead.
- **Detalle.** `cs click --role button --name "<nombre del lead>"` (el de C01 es "Contacto simulado") y luego `cs snapshot --within "Detalle del día"`. El panel trae el heading con la fecha larga ("Sábado 20 de marzo de 2027") y el article del recinto con "Apartado tentativo" y "Faltan 47/48 h para expirar". El apartado de C01 trae cotización en $0, así que muestra "Sin cotización todavía" y "Cotizar".
- **Cotizar.** `cs click --within "Detalle del día" --role button --name Cotizar` y `cs wait-settle` → `quieto en /cotizador/<id>`, la cotización ligada al apartado. Vuelve con `cs goto /calendario` y los "Mes siguiente".
- **Liberar.** `cs click --within "Detalle del día" --role button --name "Liberar fecha"` y luego `cs click --within "Liberar fecha" --role button --name "Liberar fecha"` (el botón del diálogo). Luego `cs snapshot --within "Detalle del día"`: la tarjeta pasa a "Disponible" y el chip desaparece. Con el navegador integrado se probó el 20/11/2026: el HOLD salió de marzo y la bitácora dice "Fecha liberada desde el calendario: 20/03/2027".
- **Lado del dato.**
  - `cs api-get "/calendar?month=2027-03" --expr "d => JSON.stringify(d).includes('HOLD')"` → `false`. Antes de liberar, guarda el id del apartado desde ese mismo GET sin `--expr`.
  - `cs api-post /holds/<id>/release` → `409 …`.
  - `cs api-get /crm/leads/$LID/activity --expr "d => JSON.stringify(d).includes('Fecha liberada desde el calendario')"` → `true`. Es la bitácora de A03.

## Gotchas

- "Liberar fecha" abre el diálogo "Liberar fecha": "Cancelar" o Esc no liberan nada.
- El apartado solo se liga a la cotización si coinciden el lead, el recinto y la fecha exactos. Si la cotización tiene total 0, también sale "Sin cotización todavía".
- No aparecen los apartados vencidos ni las citas sin recinto.
- Las horas restantes comparan el reloj del navegador con `expires_at`, que viene del servidor.
- Las celdas vacías son botones con nombre "<Recinto>, <fecha larga>": `cs click --role button --name "Salón Gran Imperial, sábado 20 de marzo de 2027"`. Copia el nombre exacto del snapshot.
