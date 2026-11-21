# Calendario (A04)

"Disponibilidad de salones" muestra un mes, recinto por recinto. En cada día puede haber tres cosas:
- un evento confirmado: chip navy con el título;
- un apartado de 48 h vigente: chip dorado con el nombre del lead;
- una cita con recinto: `Cita HH:MM`.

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

## Driving it with the built-in browser

Precondición: un apartado vigente.
- **Camino de usuario:** el guion C01 del simulador (ver [simulador-whatsapp.md](simulador-whatsapp.md)), que aparta Salón Gran Imperial el 20/03/2027.
- **Por API, como Mariana:**
  1. `POST /api/v1/crm/leads`
  2. `POST /api/v1/quotations {lead_id}`
  3. `PATCH /api/v1/quotations/{id} {event_date, location_id}`
  4. `POST /api/v1/quotations/{id}/hold`

Pasos:
- **Ver.** Abre `/calendario`. El heading dice "Disponibilidad de salones". Pulsa "Mes siguiente" hasta el mes del apartado. El chip es un botón con el nombre completo del lead.
- **Detalle.** Haz clic en el chip. Se abre el complementary "Detalle del día", con un heading con la fecha larga ("Sábado 20 de marzo de 2027") y el article del recinto con "Apartado tentativo" y "Faltan 47/48 h para expirar".
- **Liberar.** Acepta el diálogo nativo y haz clic en "Liberar fecha". Con el navegador integrado, antes del clic ejecuta `window.confirm=()=>true` con `javascript_tool`, porque el pane no acepta el `confirm()` (probado el 20/11/2026: el HOLD salió de marzo y la bitácora dice "Fecha liberada desde el calendario: 20/03/2027"). La tarjeta pasa a "Disponible" y el chip desaparece.
- **Lado del dato.**
  - `GET /api/v1/calendar?month=2027-03` ya no trae el HOLD.
  - Repetir `POST /api/v1/holds/{id}/release` da 409.
  - La bitácora del lead en A03 dice "Fecha liberada desde el calendario".

## Gotchas

- "Liberar fecha" usa `window.confirm`. Acepta el diálogo antes del clic, o la acción no ocurre.
- El apartado solo se liga a la cotización si coinciden el lead, el recinto y la fecha exactos. Si la cotización tiene total 0, también sale "Sin cotización todavía".
- No aparecen los apartados vencidos ni las citas sin recinto.
- Las horas restantes comparan el reloj del navegador con `expires_at`, que viene del servidor.
- Las celdas vacías son botones con nombre "<Recinto>, <fecha larga>".
