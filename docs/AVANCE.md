# Avance · Fase 1

| Sprint | Estado |
|---|---|
| 1 · Base, multi-tenant y CRM Kanban | ✅ Aprobado por MrM (04/11/2026) |
| **2 · Ficha del lead, catálogo y recintos** | **Terminado; espera la revisión de MrM** |
| 3 · Motor de reglas y cotizador | Pendiente |
| 4 · PDF, cierre comercial y dashboard | Pendiente |

Plan: `docs/PLAN_FASE1.md` · Decisiones: `docs/DECISIONES.md` · Sprints de 1 semana (DEC).

---

## Sprint 2

### 1. Ajustes aprobados al cierre del Sprint 1
Cada ajuste tiene su migración, sus pruebas y su commit.

| # | Ajuste | Qué se hizo | Pruebas |
|---|---|---|---|
| 1 | **Listas cerradas y P-19** | Enums `event_type` (BODA, XV_ANOS, CORPORATIVO, ANIVERSARIO, OTRO; se usa en LEADS y en EVENTS) y `lead_source` (WHATSAPP, WEB, REDES_SOCIALES, REFERIDO, MANUAL). La migración `0002` convierte el texto libre existente; lo que no reconoce pasa a OTRO o MANUAL. `ambiance_preferences` se valida con la forma de SRS §5 `/ai/render-decoration` y rechaza campos extra | `test_listas_cerradas_de_tipo_y_origen`, `test_preferencias_de_ambientacion_con_forma_del_srs`, `test_migrations.py` (migración de datos real: baja a 0001, inserta texto libre y vuelve a subir) |
| 2 | **Teléfono E.164 + duplicados** | Se normaliza al crear y al editar con `phonenumbers`, +52 por defecto. También acepta el prefijo `521` que WhatsApp usa para móviles de México, lo que sirve para la Fase 3. Un número inválido da 422. `POST`/`PATCH` devuelven `possible_duplicates` del mismo tenant, sin bloquear. La migración `0003` normaliza los teléfonos existentes y crea el índice (`tenant_id`, `phone`) | `test_phones.py`: formatos de México, otros países, inválidos, alta y edición, aviso solo dentro del tenant |
| 3 | **Archivado de leads** | `DELETE` marca `archived_at` (soft delete) y solo lo puede hacer ADMIN. El lead archivado no sale en el Kanban, se consulta por id, no se edita (409) y sigue apareciendo como posible duplicado. Migración `0004` | `test_archivar_solo_admin_y_conserva_historial`, `test_ventas_no_puede_archivar` |
| 4 | **EVENTS con recinto + apartado de 48 h** | `events.location_id` (FK RESTRICT) y `tenant_id`, con índice único (recinto, fecha). Tabla **`date_holds`**: recinto + fecha + lead + `expires_at` + estado (ACTIVE/RELEASED/CONVERTED/EXPIRED), con un solo apartado ACTIVE por recinto y fecha (índice único parcial). Migración `0005`. La lógica de apartar, vencer y convertir es del Sprint 4 | `test_agenda.py`: no hay dos eventos el mismo día en el mismo recinto, un solo apartado vigente, no se borra un recinto con eventos, y EVENTS conserva sus atributos del SRS |
| 5 | **Zonas exteriores (Fase 2)** | Anotado como pendiente en DECISIONES: el SRS §2.1 menciona "Jardines y Zonas Exteriores", pero `area_type` solo tiene MESAS/ENTRADA/PISTA | No aplica |

### 2. Lo planeado para el Sprint 2

**Core API**
| Endpoint | Qué hace | Fuente |
|---|---|---|
| `GET/POST/PATCH/DELETE /api/v1/catalog/items` | Catálogo de banquete, servicios y decoración: categoría, nombre, foto (URL), precio, **SKU único por tenant**, **unidad de cobro** y **disponible en cotizador**. Filtros por categoría, disponibilidad y búsqueda. Solo ADMIN edita | SRS §4 DECORATION_CATALOG, §6 · DEC P-7, P-8 · Operativo §1.1 |
| `GET/POST/PATCH /api/v1/locations` | Recintos con `lat`/`lng`, guardados como `geography(POINT, 4326)` en PostGIS. Solo ADMIN da de alta y edita | SRS §4 LOCATIONS · Operativo §5 Fase A |
| `GET/POST/PATCH /api/v1/crm/leads/{id}/appointments` | Citas y degustaciones del lead (programada, confirmada, realizada, cancelada); reagendar | Operativo §2.1 · DEC APPOINTMENTS |
| `GET /api/v1/crm/leads/{id}/activity` | Bitácora automática: alta, edición (con los campos que cambiaron), etapa, citas y archivado | A03 · Operativo §2.6 · DEC LEAD_ACTIVITIES |
| `GET /api/v1/crm/leads` | Ahora incluye `next_appointment`, la próxima cita vigente, en una sola consulta | A02 "Cita agendada" |

Migración `0006`: campos P-8 del catálogo y tablas `appointments` y `lead_activities`.

**Web**
- **A08 Catálogo** (`/catalogo`):
  - Vista de galería y de tabla, filtros por categoría con conteo, búsqueda, panel de detalle e indicador "N insumos activos".
  - El interruptor "Disponible en cotizador" solo funciona para ADMIN; los demás lo ven deshabilitado.
  - Alta, edición y borrado de insumos, también solo ADMIN.
- **A03 Ficha del lead** (`/crm/[id]`, se abre desde el nombre en el Kanban):
  - Expediente editable y selector de etapa.
  - Citas: agendar, cambiar estado y reagendar.
  - Cotizaciones vinculadas (vacío hasta el Sprint 3).
  - Montajes de catálogo seleccionados, tomados de las preferencias P-19.
  - Bitácora.
  - Botón "Archivar" (solo ADMIN) y aviso de posibles duplicados al editar el teléfono.
  - "Registrar anticipo" aparece deshabilitado hasta el Sprint 4.
  - La columna del chat de WhatsApp queda como hueco hasta la Fase 3.
- **Recintos** (`/recintos`, con A09 como base visual): tarjetas de recinto, con alta y edición de nombre, dirección y coordenadas (enlace a OpenStreetMap).
- **Barra superior:** el **recinto activo** ya funciona; filtra el Kanban por el recinto preferido del lead y se guarda en el navegador.
- **Kanban:**
  - Etiquetas de las listas cerradas.
  - El nombre del lead lleva a su ficha.
  - Tarjeta de la próxima cita (como en A02).
- **Formulario de lead** (alta y edición): listas desplegables de tipo, origen y recinto, y aviso de duplicados.
- **Seed:** ahora también crea 2 recintos, 13 insumos tomados de A06 y A08, recintos preferidos y 3 citas. Funciona sobre una base vacía o sobre una que ya tiene los datos del Sprint 1.

## Cómo correrlo (Windows)
Los pasos 1 a 5 son los mismos del Sprint 1.

1. Abre **Docker Desktop**.
2. Si es otro equipo: `.env` en la raíz con `JWT_SECRET` (ver `.env.example`).
3. Base de datos + API (aplica las migraciones 0001 a 0006):
   ```bash
   docker compose up -d --build
   ```
4. Datos demo (agrega los del Sprint 2 si ya tenías los del Sprint 1):
   ```bash
   docker compose exec core-api python -m app.seed
   ```
5. Web:
   ```bash
   cd apps/web
   ```
   ```bash
   npm install
   ```
   ```bash
   npm run dev
   ```
   Abre http://localhost:3000 y entra con un usuario de `services/core-api/app/seed.py`. Con Mariana (ADMIN) ves todas las acciones; con Carlos (SALES), el catálogo y los recintos son de solo lectura.
6. Pruebas del core-api (con el contenedor `db` arriba):
   ```bash
   cd services/core-api
   ```
   ```bash
   .venv\Scripts\pip install -r requirements-dev.txt
   ```
   ```bash
   .venv\Scripts\python -m pytest
   ```
7. Pruebas de interfaz (con la API y los datos demo arriba; la primera vez instala el navegador):
   ```bash
   cd apps/web
   ```
   ```bash
   npx playwright install chromium
   ```
   ```bash
   npx playwright test
   ```

## Pruebas que pasan
- **pytest: 53/53** (unos 25 s):

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_schema.py` | 5 | Esquema v5.0 del SRS §4 |
| `test_auth.py` | 5 | Autenticación y roles |
| `test_leads.py` | 11 | CRUD del lead, aislamiento, listas cerradas, P-19 y archivado |
| `test_phones.py` | 9 | E.164 y duplicados |
| `test_migrations.py` | 1 | Migración de datos 0002 |
| `test_agenda.py` | 4 | EVENTS con recinto y apartados |
| `test_catalog.py` | 5 | Catálogo: CRUD, permisos, validaciones, SKU único y aislamiento |
| `test_locations.py` | 4 | Recintos: PostGIS, validaciones, permisos y aislamiento |
| `test_appointments.py` | 4 | Citas, próxima cita, tenant y archivado, y bitácora |
| `test_openapi.py` | 4 | La spec sigue siendo OpenAPI 3.0.3 válida |
| `test_seed.py` | 1 | El seed es completo y repetible |

- Las migraciones 0001 a 0006 suben y bajan limpias, y `alembic check` no detecta diferencias con los modelos.
- **Playwright: 5/5**, contra la API y la web reales:
  - A08: el ADMIN da de alta un insumo; el SKU duplicado da error; desactiva, edita, filtra y elimina.
  - A08: el ejecutivo de ventas solo consulta.
  - A03: agenda y confirma una cita, cambia la etapa, edita el teléfono con aviso de duplicado y archiva.
  - Kanban: próxima cita, filtro por recinto activo y enlace a la ficha.
  - Recintos: alta y edición con coordenadas.
- `tsc --noEmit` y `next build` sin errores.

## Desviaciones y pendientes
**Para revisar** (registrado en DECISIONES, "Diseño del Sprint 2"): estas listas las derivé de los documentos y los mockups; confírmalas o ajústalas.
- Las 12 **categorías** del catálogo: 5 del SRS §2.2, 3 zonas del SRS §2.1 y 4 de banquete y servicios, según A06 y P-7.
- Las **unidades de cobro**: por evento, por persona, por pieza y por servicio.
- Los **estados de cita**: programada, confirmada, realizada y cancelada.
- La tabla nueva **LEAD_ACTIVITIES** para la bitácora.

**Fuera de este sprint** (por plan o por fase):
- **Catálogo:** la foto es una URL, porque la subida de archivos llega con el almacenamiento de imágenes de la Fase 2. Stock y variantes de acabado quedan para después (P-8). "Usado en renders IA" llega en la Fase 2.
- **Recintos:** A09 muestra m², aforo, fotos por zona y croquis. Aforo y m² no están en LOCATIONS del SRS; si los quieres, se registran como propuesta. Fotos y croquis son de las Fases 2 y 4. No hay borrado de recintos (el plan no lo incluye, y un recinto con eventos o apartados no se puede borrar).
- **A03:** no están "Descargar expediente" ni el folio del lead, porque ningún documento los define. La disponibilidad de la fecha ("Fecha disponible") se valida al apartar, en el Sprint 4.
- **Apartado de 48 h:** solo existe la tabla. Apartar, vencer, convertir y cruzar contra EVENTS es del Sprint 4.

**Atajos conocidos** (marcados con `shortcut:` en el código):
- El borrado de un insumo es físico. En el Sprint 3, QUOTATION_ITEMS lo va a referenciar y un insumo ya cotizado no se podrá borrar.
- Siguen los del Sprint 1: token en `localStorage` y Kanban sin paginar.

**Datos de desarrollo:**
- En tu base local, los 9 leads demo del Sprint 1 tenían el mismo teléfono (+528100000000), así que todos salían como duplicados. Les asigné números distintos con un `UPDATE` directo, solo en desarrollo. El seed ya genera números distintos.
- Las pruebas de Playwright escriben en la base de desarrollo: dejan leads "Prueba E2E …" archivados y reutilizan siempre el recinto "Terraza E2E".

**Nota técnica:** no corras `next build` mientras `npm run dev` está activo, porque comparten `.next` y el servidor de desarrollo empieza a dar 500. Si pasa, detenlo, borra `apps/web/.next` y vuelve a arrancarlo.

## Qué sigue · Sprint 3 (PLAN_FASE1.md)
- **Motor de reglas** (`BUSINESS_RULES` + P-9 + tabla COUPONS): esquema de pagos 30/40/30, cancelación por tramos, tolerancia de aforo y costo por excedente, horas extra, descuento por volumen, recargo festivo, vigencia de la cotización, apartado de 48 h e IVA configurable (P-11). Pantalla **A07**.
- **Cotizador** (`QUOTATIONS` + `QUOTATION_ITEMS`): conceptos desde el catálogo activo ("disponible en cotizador"), cálculo de subtotal, descuento y total con las reglas, y cupones (P-13: no se acumulan). Pantalla **A06** y "Cotizaciones vinculadas" en A03.

---

## Sprint 1 (aprobado) · resumen
- Monorepo con core-api, whatsapp-broker y ai-pipeline (esqueletos), web y mobile (README); docker-compose con PostGIS en 127.0.0.1:5433.
- Esquema v5.0 completo (SRS §4) más TENANTS y USERS; JWT por tenant; aislamiento por `tenant_id`; OpenAPI 3.0.3 "Event, AI Visual Rendering & CRM API" 5.0.0 con los 4 endpoints del SRS §5 (los de fases futuras responden 501).
- Web: tokens de IDENTIDAD_VISUAL, layout del portal, login y Kanban A02.
