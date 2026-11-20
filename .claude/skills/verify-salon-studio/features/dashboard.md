# Dashboard (A01)

Es el inicio del portal. Tiene un saludo según la hora ("Buenos días/Buenas tardes/Buenas noches, <nombre>."), un selector de mes, 4 KPI (Leads activos, Tasa de conversión, Eventos del mes, Ingresos por anticipos) y dos listas: "Próximos eventos" y "Pagos vencidos o próximos". ADMIN y SALES ven lo mismo. Todo se filtra solo por tenant: el recinto activo no cambia ningún número.

## Sub-features

- `dash-kpi` los 4 KPI como `section` con su título. "Ver desglose →" lleva a `/crm` o a `/cotizador`.
- `dash-mes` el grupo "Mes", con "Mes anterior" y "Mes siguiente", cambia Eventos del mes y los anticipos del mes.
- `dash-listas` "Próximos eventos" (máximo 8, con anticipo cubierto) y "Pagos vencidos o próximos" (los que vencen en 7 días o menos).

## How to get to it (user POV)

- Menú lateral → "Dashboard", o `/` después del login.

## Driving it with the built-in browser

Preconditions: sesión de Mariana.

- **Base.** Lee `GET /api/v1/dashboard/summary` con el Bearer y anota `leads_active`, `won` y `deposits_month`. La región "Leads activos" debe mostrar `leads_active`.
- **Cambio.** Registra un anticipo que cubra una cotización enviada (receta de [cotizador.md](cotizador.md)) y recarga. Ahora "Próximos eventos" trae el evento, "Ingresos por anticipos" sube lo pagado y "Tasa de conversión" muestra un ganado más.
- **Mes.** Pulsa "Mes siguiente" hasta el mes del evento. "Eventos del mes" muestra el tipo ("boda").
- **Lado del dato.** `GET /api/v1/dashboard/summary?month=AAAA-MM` devuelve `events_month_by_type` y `upcoming_events[].payment_status`.

## Gotchas

- El saludo depende de la hora: búscalo con una regex.
- El mes inicial sale del reloj del navegador, y el "hoy" del servidor usa la zona del salón. Cerca de medianoche o de fin de mes pueden no coincidir.
- Solo cuentan los pagos `DEPOSIT`, por `paid_at`. El 2.º pago y la liquidación no suman.
- "meta 30%" es un valor fijo. "Enviar recordatorio" siempre está deshabilitado.
