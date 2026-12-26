# CRM Kanban (A02)

`/crm` tiene 7 columnas (Nuevo, Contactado, Cita agendada, Propuesta enviada, Calificado, Ganado, Perdido), cada una con su conteo y su suma. Arriba están los chips de tipo de evento, los filtros "Vendedor" y "Origen", "Buscar prospecto" y "Pipeline estimado total" (no cuenta WON ni LOST). Entran ADMIN y SALES. Las etapas del SRS (`NEW`, `QUALIFIED`, `WON`) existen junto con las extendidas de DECISIONES.

## Sub-features

- `kb-nuevo` "Nuevo lead" (barra superior) abre el diálogo "Nuevo lead"; "Guardar lead" llama `POST /api/v1/crm/leads` y el lead entra en NEW. Con un teléfono repetido sale "Lead guardado." con aviso de duplicado.
- `kb-mover` arrastra la tarjeta o usa el select "Mover <nombre> a otra etapa" y confirma con Enter o con el botón "Mover <nombre>". Nadie pasa un lead a Ganado a mano ni lo saca de Ganado: eso pasa al registrar el anticipo.
- `kb-filtros` el buscador local, los chips, Vendedor/Origen y el "Recinto activo" de la barra superior (filtra por recinto preferido).
- `kb-cita` la tarjeta muestra "Próx: <cita>" con la próxima cita programada. Sin cita, muestra la siguiente acción.

## How to get to it (user POV)

- Menú lateral → "CRM de Leads". "Nuevo lead" (barra superior) y "Nuevo Lead" (menú lateral) abren el mismo diálogo.

## Driving it with control-salon

Preconditions: `cs login carlos` o `cs login mariana`, y `cs goto /crm`.

- **Crear.**
  1. `cs click --role button --name "Nuevo lead" --exact`.
  2. `cs fill --label "Nombre o empresa *" --value "Prueba <hora>"`.
  3. `cs fill --label "Teléfono (WhatsApp) *" --value <teléfono nuevo de 10 dígitos>`. Con otro largo sale "Revisa el campo: teléfono" y el diálogo sigue abierto.
  4. `cs click --role button --name "Guardar lead"`.
  5. `cs snapshot --within Nuevo` → la tarjeta "Prueba <hora>" está en la columna "Nuevo".
- **Buscar.** `cs fill --label "Buscar prospecto" --value "<hora>"` y `cs snapshot` → queda 1 tarjeta.
- **Mover.** `cs select --label "Mover Prueba <hora> a otra etapa" --value "Mover a: Contactado"` → `elegido: CONTACTED`, y `cs click --role button --name "Mover Prueba <hora>" --exact`. Luego `cs snapshot --within Contactado` → la tarjeta pasó a "Contactado". En el snapshot, la opción "Mover a: Ganado" sale `[disabled]`. El arrastre no tiene comando.
- **Recinto.** `cs select --label "Recinto activo" --value "Jardín Principal"` y `cs snapshot`: hay tarjeta (heading) de "Ana Paula Santos" y no de "Lucía Canales" (su nombre sigue como `option` de un filtro). Al terminar, `cs select --label "Recinto activo" --value "Todos los recintos"`.
- **Cita.** `cs fill --label "Buscar prospecto" --value Lucía` y `cs wait-text "Recorrido con montaje muestra"`. El seed pone esa cita a 2 días de hoy.
- **Lado del dato.**
  - `LID=$(cs api-get /crm/leads --expr "d => (d.items ?? d).find(l => JSON.stringify(l).includes('Prueba <hora>')).id")`.
  - `cs api-get /crm/leads/$LID --expr "d => d.stage"` → `CONTACTED`, después de mover.
  - `cs api-get /crm/leads/$LID/activity --expr "d => JSON.stringify(d).includes('Movió de Nuevo a Contactado')"` → `true`.
  - `cs api-post /crm/leads/$LID/stage --method PATCH --json '{"stage":"WON"}'` → `409 …` ("Un lead se gana al registrar el anticipo…").

## Gotchas

- Hay dos botones: "Nuevo lead" (banner) y "Nuevo Lead" (menú). Usa `--exact`.
- El recinto activo vive en `localStorage["salon.location"]` del Chromium de control-salon, que dura hasta `verify.sh down`. Si el tablero sale vacío, vuelve a "Todos los recintos".
- La "Búsqueda global" de la barra superior está deshabilitada ("próximamente"). "Buscar prospecto" busca solo nombre, apellido y teléfono.
- En el diálogo "Nuevo lead" los campos se encuentran por su etiqueta ("Nombre o empresa *", "Teléfono (WhatsApp) *"). El aviso "Lead guardado." puede no alcanzar a verse: confirma con la tarjeta.
- El snapshot muestra el select de mover como `combobox "Mover <nombre> a otra etapa"` con sus opciones.
- Cerrar sesión en la web sube `session_version`. `cs api-*` pide un token nuevo en cada llamada, así que no le afecta.
- El select de mover es transparente (opacidad 0) hasta que recibe el foco.
