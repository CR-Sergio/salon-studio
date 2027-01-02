# Dashboard (A01)

Es el inicio del portal. Tiene un saludo según la hora ("Buenos días/Buenas tardes/Buenas noches, <nombre>."), un selector de mes, 4 KPI (Leads activos, Tasa de conversión, Eventos del mes, Ingresos por anticipos) y dos listas: "Próximos eventos" y "Pagos vencidos o próximos". ADMIN y SALES ven lo mismo. El "Recinto activo" de la barra superior filtra los números (`location_id`): leads por su recinto preferido; eventos, anticipos y pagos por el recinto del evento o de la cotización. La "Búsqueda global" sigue deshabilitada: está en el roadmap (docs/AVANCE.md).

## Sub-features

- `dash-kpi` los 4 KPI como `section` con su título. "Ver desglose →" lleva a `/crm` o a `/cotizador`.
- `dash-mes` el grupo "Mes", con "Mes anterior" y "Mes siguiente", cambia Eventos del mes y los anticipos del mes.
- `dash-listas` "Próximos eventos" (máximo 8, con anticipo cubierto) y "Pagos vencidos o próximos" (los que vencen en 7 días o menos).
- `dash-modo` el botón "Modo oscuro" de la barra superior (está en todo el portal) cambia el modo y se conserva al recargar.

## How to get to it (user POV)

- Menú lateral → "Dashboard", o `/` después del login.

## Driving it with control-salon

Preconditions: `cs login mariana`.

- **Base.**
  1. `cs api-get /dashboard/summary --expr "d => ({leads_active: d.leads_active, won: d.won, deposits_month: d.deposits_month})"` y anota los tres.
  2. `cs goto /dashboard` y `cs snapshot --path .verify-run/evidencia/dashboard/antes.txt`. La sección "Leads activos" muestra `leads_active`.
- **Cambio.** Registra un anticipo que cubra una cotización enviada (receta de [cotizador.md](cotizador.md)). Luego `cs goto /dashboard` y `cs snapshot`. Ahora "Próximos eventos" trae el evento, "Ingresos por anticipos" sube lo pagado y "Tasa de conversión" muestra un ganado más.
- **Mes.** Repite `cs click --role button --name "Mes siguiente"` hasta el mes del evento. Después `cs snapshot --within "Eventos del mes"` → el conteo y el tipo ("1 boda"). Las secciones KPI son `region` con `aria-label`, así que `--within "<título>"` las encuentra.
- **Recinto activo.**
  1. `cs select --label "Recinto activo" --value "Jardín Principal"` y `cs snapshot --within "Leads activos"` → el número de leads con ese recinto preferido; el subtítulo dice "Resumen comercial y de eventos de Jardín Principal.".
  2. `JID=$(cs api-get /locations --expr "d => d.find(l => l.name === 'Jardín Principal').id")` y `cs api-get "/dashboard/summary?location_id=$JID" --expr "d => d.leads_active"` → el mismo número.
  3. Al terminar, `cs select --label "Recinto activo" --value "Todos los recintos"`.
- **Modo.** `cs click --role button --name "Modo oscuro"` y `cs snapshot` → el botón sale `[pressed]`. Repite `cs goto /dashboard`: sigue `[pressed]`. Otro clic regresa al claro.
- **Lado del dato.** `cs api-get "/dashboard/summary?month=AAAA-MM" --expr "d => ({tipos: d.events_month_by_type, pagos: d.upcoming_events.map(e => e.payment_status)})"`.

## Gotchas

- El saludo depende de la hora: en el snapshot busca "Buenos días", "Buenas tardes" o "Buenas noches".
- El mes inicial sale del reloj del navegador, y el "hoy" del servidor usa la zona del salón. Cerca de medianoche o de fin de mes pueden no coincidir.
- Solo cuentan los pagos `DEPOSIT`, por `paid_at`. El 2.º pago y la liquidación no suman.
- "meta 30%" es un valor fijo. "Enviar recordatorio" siempre está deshabilitado (`[disabled]` en el snapshot).
