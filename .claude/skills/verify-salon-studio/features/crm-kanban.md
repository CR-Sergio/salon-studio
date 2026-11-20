# CRM Kanban (A02)

`/crm` tiene 7 columnas (Nuevo, Contactado, Cita agendada, Propuesta enviada, Calificado, Ganado, Perdido), cada una con su conteo y su suma. Arriba están los chips de tipo de evento, los filtros "Vendedor" y "Origen", "Buscar prospecto" y "Pipeline estimado total" (no cuenta WON ni LOST). Entran ADMIN y SALES. Las etapas del SRS (`NEW`, `QUALIFIED`, `WON`) existen junto con las extendidas de DECISIONES.

## Sub-features

- `kb-nuevo` "Nuevo lead" (barra superior) abre el diálogo "Nuevo lead"; "Guardar lead" llama `POST /api/v1/crm/leads` y el lead entra en NEW. Con un teléfono repetido sale "Lead guardado." con aviso de duplicado.
- `kb-mover` arrastra la tarjeta o usa el select "Mover <nombre> a otra etapa". Nadie pasa un lead a Ganado a mano ni lo saca de Ganado: eso pasa al registrar el anticipo.
- `kb-filtros` el buscador local, los chips, Vendedor/Origen y el "Recinto activo" de la barra superior (filtra por recinto preferido).
- `kb-cita` la tarjeta muestra "Próx: <cita>" con la próxima cita programada. Sin cita, muestra la siguiente acción.

## How to get to it (user POV)

- Menú lateral → "CRM de Leads". "Nuevo lead" (barra superior) y "Nuevo Lead" (menú lateral) abren el mismo diálogo.

## Driving it with the built-in browser

Preconditions: sesión de Carlos o de Mariana.

- **Crear.** En el banner, "Nuevo lead". Llena "Nombre o empresa *" con `Prueba <hora>` y "Teléfono (WhatsApp) *" con un número nuevo. "Guardar lead" → la tarjeta aparece en la región "Nuevo".
- **Buscar.** Escribe el sufijo en "Buscar prospecto" → queda 1 tarjeta.
- **Mover.** En "Mover Prueba <hora> a otra etapa" elige "Mover a: Contactado" → la tarjeta pasa a la región "Contactado". "Mover a: Ganado" está deshabilitado.
- **Recinto.** Pon "Recinto activo" en "Jardín Principal" → se ve "Ana Paula Santos" y no "Lucía Canales". Al terminar, vuelve a "Todos los recintos".
- **Cita.** La tarjeta de Lucía Canales muestra "Recorrido con montaje muestra". El seed pone esa cita a 2 días de hoy.
- **Lado del dato.**
  - `GET /api/v1/crm/leads` → el lead nuevo con `stage: "CONTACTED"`.
  - `GET /api/v1/crm/leads/<id>/activity` → "Movió de Nuevo a Contactado".
  - `PATCH /api/v1/crm/leads/<id>/stage {"stage":"WON"}` → 409.

## Gotchas

- Hay dos botones: "Nuevo lead" (banner) y "Nuevo Lead" (menú). Acota la búsqueda al banner o usa `exact`.
- El recinto activo vive en `localStorage["salon.location"]` y pasa de una corrida a otra. Si el tablero sale vacío, vuelve a "Todos los recintos".
- La "Búsqueda global" de la barra superior está deshabilitada ("próximamente"). "Buscar prospecto" busca solo nombre, apellido y teléfono.
- En el diálogo "Nuevo lead" los campos no tienen nombre accesible (la etiqueta no está asociada): "Nombre o empresa *" es el primer `textbox` del diálogo y el teléfono es el `textbox type=tel` con placeholder "81 1234 5678".
- `find` muestra el select de mover con el texto de la opción elegida ("Mover a: Nuevo"); su `aria-label` sí es "Mover <nombre> a otra etapa".
- Cerrar sesión en la web sube `session_version`: un Bearer sacado antes para ese mismo usuario da 401 "No autenticado". Pide otro token después de cada "Cerrar sesión".
- El select de mover es transparente (opacidad 0) hasta que recibe el foco. `selectOption` funciona igual.
