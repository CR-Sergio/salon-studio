# Plan de la Fase 1 · Core Transaccional, CRM & Cotizaciones (Sprints 1-4)

> Fuente del alcance: **SRS §6 Fase 1**: "Multi-tenant, CRM de Leads (Kanban), catálogo de banquetes/servicios y cotizador PDF".
> Convenciones de cita: `SRS §x` = Requerimientos Técnicos v5.0 · `Op §x` = Definición Operativa v1.0 · `DEC` = `docs/DECISIONES.md` · `IV` = `docs/IDENTIDAD_VISUAL.md`.
> Lo marcado **⚠ P-n** depende de un pendiente de `DEC` (sección "Pendientes"); no se programa hasta que MrM lo resuelva.

## Reparto general

| Sprint | Tema | Mockups |
|---|---|---|
| 1 | Base del monorepo, esquema v5.0, multi-tenant, login, CRM Kanban | A02 (+ layout y login) |
| 2 | Ficha del lead, catálogo de banquetes/servicios/decoración, recintos básicos | A03, A08 |
| 3 | Motor de reglas de negocio y cotizador (cálculo) | A07, A06 |
| 4 | Cotizador PDF, vigencia, anticipo y conversión Lead → Evento, dashboard | A06 (PDF), A01 |

Fuera de la Fase 1 (no se tocan salvo como hueco visual): fotos y renders IA (SRS §6 Fase 2), WhatsApp y bot (SRS §6 Fase 3), croquis y QR (SRS §6 Fase 4). Las partes de A03/A06 que muestran chat, bot o renders se dejan como zona vacía con el estado del mockup A11, sin lógica.

---

## Sprint 1 · Base, multi-tenant y CRM Kanban

### Tablas
- Las 10 tablas del Esquema v5.0 con sus claves y atributos tal cual: `LOCATION_PHOTOS`, `DECORATION_CATALOG`, `AI_RENDER_CACHE`, `LEADS`, `QUOTATIONS`, `EVENTS`, `LOCATIONS` (`geo_coordinates` PostGIS), `GUESTS`, `INVITATIONS`, `BUSINESS_RULES` (SRS §4).
- Enums tal cual: `area_type` MESAS/ENTRADA/PISTA, `lighting_preset` WARM/AMBER/RGB_PARTY/NATURAL_DAY (SRS §4, §5).
- `stage` de LEADS: NEW, CONTACTED, APPOINTMENT, PROPOSAL_SENT, QUALIFIED, WON, LOST (SRS §4 + DEC "Etapas del CRM").
- `TENANTS` y `USERS` con rol (DEC "Tablas adicionales"). Roles de Op §1.1: Administrador del Salón/Gerente, Ejecutivo de Ventas/Planner, Anfitrión. El Invitado no inicia sesión: entra por WhatsApp (Op §1.1). ⚠ P-3
- Campos extra de LEADS que pide el Kanban (tipo de evento, fecha, invitados, origen, responsable, puntuación). ⚠ P-1
- `tenant_id` en `LOCATIONS`, que en el SRS no lo tiene. ⚠ P-2

### Endpoints (OpenAPI 3.0.3, título "Event, AI Visual Rendering & CRM API", versión 5.0.0, prefijo `/api/v1`, SRS §5)
- `POST /api/v1/crm/leads`: "Captura nuevo lead vinculando preferencias de ambientación y presupuesto" (SRS §5). Guarda `first_name`, `phone`, `budget`, `stage=NEW` (SRS §4 LEADS).
- CRUD para el Kanban: `GET /api/v1/crm/leads` (filtros por etapa), `GET/PATCH/DELETE /api/v1/crm/leads/{id}`, `PATCH /api/v1/crm/leads/{id}/stage` (DEC "Etapas del CRM"; el SRS §3 pide "pipeline Kanban").
- `POST /api/v1/auth/login` y `GET /api/v1/auth/me` (multi-tenant, SRS §6 Fase 1). ⚠ P-4
- Los otros 3 endpoints obligatorios (`/locations/{id}/photos`, `/ai/render-decoration`, `/webhooks/whatsapp`) quedan **declarados** en el OpenAPI con su esquema exacto y responden `501 Not Implemented` hasta su fase (SRS §5, §6). Así el contrato está completo desde el día 1.

### Reglas de negocio
- Aislamiento: toda consulta se filtra por `tenant_id` del usuario autenticado; un tenant nunca ve ni modifica datos de otro (SRS §6 Fase 1 "Multi-tenant").
- Un lead nuevo entra en `NEW` (SRS §4 LEADS).
- Mover a `WON` desde el Kanban: ⚠ P-6 (Op §2.3 dice que el lead pasa a GANADO al pagar el anticipo).

### Pantallas
- Layout del portal: menú lateral azul noche de 260 px y barra superior (IV "Layout del portal").
- Login (no hay mockup; se arma con los tokens de IV).
- **A02 CRM Kanban** conectado a la API, con las 7 columnas de DEC. Sus filtros (Bodas/XV/Corporativo, vendedor, origen) dependen de ⚠ P-1. "Bot IA atendiendo / Tomar chat" se muestra apagado hasta la Fase 3. "Descargar reporte" y "Vista lista" no entran en el Sprint 1.

### Infraestructura
- Monorepo: `services/core-api`, `services/whatsapp-broker` (esqueleto), `services/ai-pipeline` (esqueleto), `apps/web`, `apps/mobile` (README) (SRS §1.1, DEC frontend/móvil).
- docker-compose con PostgreSQL + PostGIS y core-api (SRS §4).
- SQLAlchemy + Alembic (decisión técnica de implementación; se registra en DEC).

### Pruebas (pytest)
- Migración: existen las 10 tablas con sus columnas y enums exactos (SRS §4).
- Aislamiento: el usuario del tenant A recibe 404 al leer, editar o borrar un lead del tenant B y no lo ve en el listado.
- `POST /crm/leads`: crea con `stage=NEW`; valida campos obligatorios.
- Cambio de etapa: solo acepta valores del enum.
- Login: credenciales correctas devuelven token; incorrectas, 401; sin token, 401.
- OpenAPI: `info.title`, `info.version` = 5.0.0, `openapi` = 3.0.3 y los 4 paths del SRS §5 presentes.

### Terminado cuando
`docker compose up` levanta BD y API; `alembic upgrade head` crea el esquema; pytest en verde; en el navegador se inicia sesión, se ven los leads del tenant en el Kanban de A02, se crea uno y se mueve de columna, y el cambio persiste. `docs/AVANCE.md` escrito.

---

## Sprint 2 · Ficha del lead, catálogo y recintos

### Ajustes aprobados por MrM al cierre del Sprint 1 (entran en este sprint)
1. **Listas cerradas y P-19** (DEC): `source` y `event_type` pasan a enums y se migran los datos; `ambiance_preferences` se valida con el contrato de SRS §5 `/ai/render-decoration`.
2. **EVENTS + `location_id` + `tenant_id`**, con índice único (recinto, fecha), y tabla **DATE_HOLDS** para el apartado de 48 h (Operativo §2.1, §2.3; DEC). La lógica de apartar, vencer y convertir es del Sprint 4.
3. **Teléfono en E.164** (+52 por defecto) al crear y editar, con aviso de posibles duplicados por (tenant, teléfono). Lo necesita el bot de la Fase 3 (SRS §3).
4. **Archivado de leads** (soft delete) solo para ADMIN; los archivados no salen en el Kanban (Operativo §2.6).
5. Pendiente anotado para la Fase 2: "Jardines y Zonas Exteriores" (SRS §2.1) vs. `area_type` (SRS §4).

Cada ajuste lleva sus pruebas.

### Tablas
- `DECORATION_CATALOG` (category, item_name, texture_sample_url, unit_price) (SRS §4).
- Dónde viven los conceptos de banquete y servicios (renta, menú, barra, logística): ⚠ P-7. El SRS §6 dice "catálogo de banquetes/servicios" y solo define `DECORATION_CATALOG`.
- Campos de A08 que no están en el SRS (SKU, stock, variantes, "disponible en cotizador", unidad de cobro): ⚠ P-8.
- `LOCATIONS` (name, address, geo_coordinates PostGIS) (SRS §4), solo alta y edición; las fotos son Fase 2.
- `APPOINTMENTS` para las citas del lead (DEC "Tablas adicionales"; Op §2.1 "Agendamiento de cita").

### Endpoints
- `GET/POST/PATCH/DELETE /api/v1/catalog/items` (Op §1.1: el administrador configura catálogos; Op §5 Fase A).
- `GET/POST/PATCH /api/v1/locations` (Op §5 Fase A "Alta de salones"; SRS §4 LOCATIONS).
- `GET /api/v1/crm/leads/{id}` con detalle completo, y `GET/POST /api/v1/crm/leads/{id}/appointments` (Op §2.1).

### Reglas de negocio
- `unit_price` no negativo; el catálogo es por tenant (SRS §4 DECORATION_CATALOG FK tenant_id).
- Solo el rol Administrador edita catálogo y recintos; el Ejecutivo solo consulta (Op §1.1).
- Categorías del catálogo: las de SRS §2.2 (Mantelería y Textiles, Sillería y Mobiliario, Vajilla/Cristalería/Cubertería, Diseño Floral, Iluminación) más las de banquete/servicios según ⚠ P-7.
- Lead Scoring: ⚠ P-5 (Op §2.1 lo pide, pero no define cómo se calcula).

### Pantallas
- **A03 Ficha del lead**: columna del expediente (datos, etapa, citas, cotizaciones vinculadas, bitácora). La columna del chat de WhatsApp queda como hueco hasta la Fase 3 (SRS §6). El selector de etapa usa las etapas de DEC, no las 5 que trae el mockup.
- **A08 Catálogo**: galería y tabla, filtros por categoría, panel de detalle, alta y edición de insumos. La etiqueta "Usado en renders IA" se apaga hasta la Fase 2.

### Pruebas
- CRUD del catálogo con aislamiento por tenant y permisos por rol.
- Alta de recinto con `geo_coordinates` válidas en PostGIS.
- Detalle del lead y alta de citas.
- Prueba de interfaz (Playwright o similar) de A03 y A08 contra la API.

### Terminado cuando
El administrador da de alta recintos e insumos; el ejecutivo abre la ficha de un lead desde el Kanban, la edita y agenda una cita; las pruebas pasan.

---

## Sprint 3 · Motor de reglas y cotizador

### Cambios aprobados por MrM al cierre del Sprint 2 (entran al inicio de este sprint)
1. **Unidades de cobro:** + POR_HORA (horas extra, Operativo §3.1) y POR_MESA (mantelería por mesa, A06/A08). Total 6.
2. **LOCATIONS:** + aforo de banquete, aforo de cóctel, superficie m², largo y ancho en metros (Operativo §1.1, §2.4, §3.1); se muestran en el alta y edición de recintos (A09).
3. **Pruebas E2E con su propia base** (creada y limpiada en cada corrida); se limpian los datos "Prueba E2E" / "Terraza E2E" de la base de desarrollo.
4. **Catálogo:** borrar un insumo = archivarlo (soft delete), porque las cotizaciones lo usan.

Diseño del motor y del cotizador: DEC "Diseño del Sprint 3" y pendiente P-21.

### Tablas
- `BUSINESS_RULES` (deposit_percentage, cancellation_policy_json) (SRS §4).
- Parámetros de Op §3.1 que el SRS no tiene como columna: segundo pago y liquidación, tolerancia de aforo y costo por persona excedente, horas extra y penalizaciones. Más los de Op §2.2: descuento por volumen, recargo por fecha festiva, cupones y vigencia de la cotización. Y el apartado de 48 h (DEC). Dónde se guardan: ⚠ P-9.
- `QUOTATIONS` (quote_number, subtotal, discount_amount, total, status) (SRS §4). Valores de `status`: ⚠ P-10.
- `QUOTATION_ITEMS` (DEC "Tablas adicionales"): conceptos de la cotización tomados del catálogo.

### Endpoints
- `GET/PUT /api/v1/business-rules` (Op §3.1 "parametrizar sin programar").
- `POST/GET/PATCH /api/v1/quotations`, `POST /api/v1/quotations/{id}/items`, `POST /api/v1/quotations/{id}/calculate` (Op §2.2 "calcula automáticamente el subtotal consumiendo el catálogo activo").

### Reglas de negocio
- Subtotal = suma de cantidad × precio unitario del catálogo activo (Op §2.2).
- El motor evalúa descuento por volumen de invitados, recargo por fecha festiva y cupón (Op §2.2; SRS §1.1 "aforos, recargos de temporada, políticas de anticipo y descuentos").
- Esquema de pagos: anticipo, segundo pago y liquidación; la suma de porcentajes debe dar 100% (Op §3.1).
- Política de cancelación por tramos de anticipación (Op §3.1) guardada en `cancellation_policy_json` (SRS §4).
- Tolerancia de aforo y cobro por persona excedente (Op §3.1).
- Impuestos (IVA 16% en A06/A07): ⚠ P-11. Moneda (MXN en mockups): ⚠ P-12.
- Si un cupón se puede sumar a otro descuento: ⚠ P-13.

### Pantallas
- **A07 Reglas de negocio**: pestañas Pagos y apartados, Cancelación, Descuentos y cupones, Aforo y extras, e Impuestos (esta última según ⚠ P-11). "Historial de versiones": ⚠ P-14.
- **A06 Cotizador**: desglose por secciones, "+ Agregar concepto del catálogo", reglas aplicadas automáticamente, cupón, resumen y esquema de pagos. "Guardar borrador" funciona; PDF y envío son del Sprint 4.

### Pruebas
- Pruebas unitarias del motor de reglas con los ejemplos de Op §3.1 (30/40/30; cancelación >90 días 80%, 30-90 días 50%, <30 días 0%; tolerancia +5%).
- Cálculo de la cotización: subtotal, descuento, total; casos límite (0 invitados, cupón vencido, porcentajes que no suman 100%).
- Aislamiento por tenant en reglas y cotizaciones.

### Terminado cuando
El administrador configura las reglas en A07; el ejecutivo arma una cotización en A06 desde el catálogo y el sistema aplica las reglas solo; los números coinciden con las pruebas.

---

## Sprint 4 · PDF, cierre comercial y dashboard

### Notas aprobadas por MrM (05/11/2026)
- **Vencimiento perezoso:** antes de crear un apartado o un evento, marcar como EXPIRED los apartados ACTIVE vencidos de ese recinto y fecha, para que un apartado viejo no bloquee la fecha.
- **Validación cruzada:** no se puede apartar una fecha que ya tiene EVENT, y no se puede crear un EVENT sobre un apartado ACTIVE de otro lead.
- **Limitación consciente:** un evento por recinto por día (coincide con "bloquear la fecha", Operativo §2.3). Si se necesitan turnos (comida y cena), será un cambio futuro.

### Correcciones aprobadas por MrM al cierre del Sprint 3 (entran al inicio de este sprint)
1. **P-21:** descuento por volumen sobre BANQUETE + BEBIDAS por defecto; se actualiza la cotización de ejemplo y sus pruebas (descuento esperado $15,840). Vigencia por defecto: 7 días (Operativo §2.2).
2. **Días festivos calculados por año:** los de ley (+31 dic) al vuelo para el año del evento; fechas propias recurrentes o únicas y exclusión de festivos de ley por salón; A07 los administra; pruebas con eventos en 2028 y 2029.
3. **Pagos con plazo vencido:** si la fecha del 2.º pago o de la liquidación ya pasó al cotizar, vence hoy y se marca; con pruebas.

Diseño del flujo comercial, PAYMENTS y dashboard: DEC "Diseño del Sprint 4".

### Tablas
- `PAYMENTS` (DEC "Tablas adicionales"), para el anticipo y los pagos siguientes.
- `EVENTS` (title, event_type, event_date, max_capacity; FK quotation_id) (SRS §4).

### Endpoints
- `GET /api/v1/quotations/{id}/pdf` (SRS §6 Fase 1 "cotizador PDF"; Op §2.2 "versión PDF profesional").
- `POST /api/v1/quotations/{id}/accept` y `POST /api/v1/quotations/{id}/payments` (Op §2.3).
- `GET /api/v1/dashboard/summary` (A01).
- Enlace web de la propuesta para el cliente (Op §2.2 "propuesta interactiva con enlace web"): ⚠ P-15.

### Reglas de negocio
- La cotización vence según la vigencia configurada (Op §2.2, "ej. 7 días").
- El PDF de la Fase 1 no lleva renders (son Fase 2). Cuando existan, llevarán la leyenda "Representación ilustrativa generada con IA" (DEC).
- Apartado tentativo de 48 h antes del anticipo (DEC); el bloqueo definitivo es con el anticipo (Op §2.3).
- Al registrar el anticipo: el lead pasa a `WON`, se crea el `EVENT` y la fecha queda bloqueada en la agenda (Op §2.3). Si el pago es en línea o lo registra el ejecutivo a mano: ⚠ P-16.
- No se puede cotizar ni bloquear una fecha ya bloqueada en el mismo recinto (Op §2.1 disponibilidad, §2.3 bloqueo). Si esto incluye la pantalla A04 Calendario: ⚠ P-17.

### Pantallas
- **A06**: botones "Descargar PDF", "Enviar propuesta al cliente" (el envío por WhatsApp es Fase 3; aquí solo enlace o descarga) y "Bloquear fecha y confirmar".
- **A03**: botón "Registrar anticipo".
- **A01 Dashboard**: leads activos, tasa de conversión, eventos del mes, ingresos por anticipos, próximos eventos y pagos vencidos o próximos. "Enviar recordatorio" se apaga hasta la Fase 3 (es por WhatsApp).

### Pruebas
- PDF generado con folio, conceptos, descuentos, total y vigencia.
- Flujo completo: lead → cotización → aceptación → anticipo → `WON` + `EVENT` creado.
- Cotización vencida no se puede aceptar; fecha ya bloqueada no se puede bloquear dos veces.
- Cifras del dashboard contra datos sembrados.

### Terminado cuando
Se recorre de punta a punta lo que cubre la Fase 1 del journey (Op §2.1 a §2.3, sin WhatsApp ni IA): se crea el lead, se cotiza con reglas, se descarga el PDF, se registra el anticipo, el lead queda `WON` y el evento aparece en el dashboard. Toda la suite pasa. **Fase 1 cerrada**, lista para empezar la Fase 2.
