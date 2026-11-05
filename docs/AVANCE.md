# Avance · Fase 1 · Sprint 1

**Estado:** Sprint 1 terminado. Espera la revisión de MrM antes de empezar el Sprint 2.
**Fecha:** 04/11/2026 · Plan: `docs/PLAN_FASE1.md` · Decisiones: `docs/DECISIONES.md`

## 1. Qué se hizo

### Base del proyecto
- Repositorio git (rama `main`) con `.gitignore`: `.env`, `node_modules`, `__pycache__`, `.venv`, `.next`. La API key de Stitch (`mockups-stitch/.env`) queda fuera.
- Monorepo con los microservicios del SRS §1.1:

| Carpeta | Qué es | Estado |
|---|---|---|
| `services/core-api` | Core API transaccional (Python + FastAPI) | **Funcionando** |
| `services/whatsapp-broker` | Broker de WhatsApp (FastAPI) | Esqueleto (`/health`), Fase 3 |
| `services/ai-pipeline` | Pipeline IA en GPU (FastAPI) | Esqueleto (`/health`), Fase 2 |
| `apps/web` | Portal web (Next.js + React + Tailwind) | **Funcionando** |
| `apps/mobile` | App móvil (Expo) | Solo README, fases posteriores |

- `docker-compose.yml` con **PostgreSQL 16 + PostGIS 3.4** (SRS §4) y el core-api.

### Core API (`services/core-api`)
- **SQLAlchemy 2 + Alembic.** La migración `0001` crea:
  - Las **10 tablas del Esquema v5.0** con sus claves y atributos exactos (SRS §4): `location_photos`, `decoration_catalog`, `ai_render_cache`, `leads`, `quotations`, `events`, `locations` (`geo_coordinates` es `geography(POINT, 4326)` con índice GIST), `guests`, `invitations` y `business_rules`.
  - Enums tal cual: `area_type` MESAS/ENTRADA/PISTA y `lead_stage` con las 7 etapas de DEC. `lighting_preset` (WARM/AMBER/RGB_PARTY/NATURAL_DAY) está en el contrato de `/ai/render-decoration`.
  - **`tenants`** y **`users`**, con rol ADMIN/SALES/HOST (DEC P-3).
  - Extensiones aprobadas: columnas extra en LEADS (P-1), `tenant_id` en LOCATIONS (P-2), `status` de QUOTATIONS (P-10) y `ambiance_preferences` (P-19, pendiente de formato).
- **Multi-tenant:** cada consulta filtra por el `tenant_id` del usuario. Un recurso de otro tenant responde 404, sin revelar que existe. Tampoco se puede asignar un responsable o un recinto de otro tenant.
- **Autenticación:** `POST /api/v1/auth/login` devuelve un JWT con `tenant_id` y rol (DEC P-4); `GET /api/v1/auth/me`. La API no arranca sin un `JWT_SECRET` de 32 caracteres o más.
- **Permisos:** el CRM es para ADMIN y SALES; el Anfitrión (HOST) recibe 403 (Operativo §1.1).
- **OpenAPI 3.0.3**, título "Event, AI Visual Rendering & CRM API", versión 5.0.0, todo bajo `/api/v1` (SRS §5). FastAPI genera 3.1 y se convierte a 3.0.3; una prueba valida el resultado con `openapi-spec-validator`.
- **Endpoints:**

| Endpoint | Fuente |
|---|---|
| `POST /api/v1/crm/leads` (entra en `NEW`, con el summary exacto del SRS) | SRS §5 |
| `GET /api/v1/crm/leads` (filtros: stage, event_type, source, assigned_user_id, q) | Kanban, SRS §3 |
| `GET` / `PATCH` / `DELETE /api/v1/crm/leads/{id}` | Kanban |
| `PATCH /api/v1/crm/leads/{id}/stage` (pasar a `WON` a mano responde 409) | DEC P-6 |
| `GET /api/v1/users` (filtro "Vendedor") | A02 |
| `POST /api/v1/locations/{id}/photos`, `POST /api/v1/ai/render-decoration`, `POST /api/v1/webhooks/whatsapp` → **501** con su contrato | SRS §5, fases 2 y 3 |

- **Datos demo:** `python -m app.seed` crea 2 tenants, 4 usuarios y los leads del mockup A02. Las credenciales están en `services/core-api/app/seed.py`.

### Web (`apps/web`)
- `tailwind.config.ts` con los tokens de `docs/IDENTIDAD_VISUAL.md`: colores, Playfair Display y Plus Jakarta Sans, radios de 12/8 px y Material Symbols.
- **Layout del portal:** menú lateral azul noche de 260 px con las secciones de IV (las que aún no existen aparecen deshabilitadas, con el sprint en que llegan) y barra superior con usuario, rol y cerrar sesión.
- **Login.** No hay mockup; se armó con los tokens.
- **A02 CRM Kanban**, conectado a la API real:
  - Las 7 columnas de DEC, con conteo y suma de presupuesto.
  - Tarjetas como las del mockup: tipo, puntos, fecha, invitados, presupuesto, origen, responsable, "Sin act." y próxima acción.
  - Filtros por tipo de evento, vendedor y origen, y búsqueda.
  - Indicadores "N leads en embudo" y "Pipeline estimado total".
  - **Arrastrar y soltar** entre columnas, más un selector "Mover a…" para teclado y lector de pantalla.
  - La columna Ganado no acepta tarjetas: avisa que se gana con el anticipo.
- **Alta de lead** desde "+ Nuevo Lead" (menú y barra), con los campos de SRS §4 y DEC P-1.

## 2. Cómo correrlo (Windows)

Requisitos ya verificados en tu equipo: Docker Desktop 29.6, Node 22.19, Python 3.11 y Git 2.39.

1. **Abre Docker Desktop** y espera a que diga "running".
2. **Secreto JWT.** Ya creé tu `.env` en la raíz con un secreto aleatorio. En otro equipo:
   ```bash
   copy .env.example .env
   ```
   y pon en `JWT_SECRET` el resultado de:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
3. **Base de datos + API:**
   ```bash
   docker compose up -d --build
   ```
   La API aplica las migraciones al arrancar.
4. **Datos demo** (solo la primera vez):
   ```bash
   docker compose exec core-api python -m app.seed
   ```
5. **Documentación de la API (Swagger):** http://127.0.0.1:8000/docs
6. **Web:**
   ```bash
   cd apps/web
   ```
   ```bash
   npm install
   ```
   ```bash
   npm run dev
   ```
   Abre http://localhost:3000 e inicia sesión con un usuario de `services/core-api/app/seed.py`. Con el usuario del tenant "Hacienda Demo" no se ven los leads del otro tenant.
7. **Pruebas del core-api** (con el contenedor `db` arriba):
   ```bash
   cd services/core-api
   ```
   ```bash
   python -m venv .venv
   ```
   ```bash
   .venv\Scripts\pip install -r requirements-dev.txt
   ```
   ```bash
   .venv\Scripts\python -m pytest
   ```

> PostgreSQL se publica en **127.0.0.1:5433**, no en el 5432, porque tu Windows ya tiene un PostgreSQL 17 en ese puerto (DEC P-20). Las pruebas usan otra base, `salon_test`, que se crea sola.

## 3. Pruebas que pasan

**21/21 en pytest** (unos 9 s):

| Archivo | Qué comprueba |
|---|---|
| `test_schema.py` (5) | Las 10 tablas con sus claves y atributos del SRS §4; las FK del SRS; los enums `area_type` y `lead_stage`; `geo_coordinates` de tipo PostGIS `geography`; tablas multi-tenant y roles |
| `test_auth.py` (5) | Login correcto con `tenant_id` en el token; login incorrecto 401; `/me`; sin token o con token falsificado 401; el Anfitrión recibe 403 en el CRM |
| `test_leads.py` (7) | Alta en `NEW`; validaciones (incluye presupuesto o invitados fuera de rango: 422, no 500); listar, filtrar, editar y borrar; movimiento por las etapas; `WON` a mano 409; **aislamiento entre tenants** (listar, leer, editar, mover y borrar); no se asigna usuario ni recinto ajeno; usuarios del tenant |
| `test_openapi.py` (4) | `openapi: 3.0.3`, título y versión; spec válida; los 4 paths del SRS §5 con su summary exacto; esquema de `render-decoration` (uuid, string[], enum de luz); 501 en las fases futuras |

Además, `alembic check` no detecta diferencias entre los modelos y la migración, y la migración sube y baja limpia.

**Web:** `tsc --noEmit` y `next build` sin errores. Revisión manual en el navegador:
- Login, carga del Kanban y alta de lead.
- Mover tarjetas, tanto arrastrando como con el selector; el cambio persiste al recargar.
- Bloqueo de la columna Ganado.
- Mensaje de error de validación en el formulario.

No hay pruebas automáticas de la interfaz; el plan las incluye a partir del Sprint 2.

## 4. Desviaciones y pendientes

**Desviaciones del mockup A02** (todas por fase o por dato que aún no existe):
- La franja "Bot IA atendiendo / Tomar chat" y la etiqueta "IA activo" no aparecen: son de WhatsApp (Fase 3) y no hay dato que las alimente. El plan decía "se muestra apagado"; preferí no mostrarla para no dar a entender que hay un bot activo.
- La cita dentro de la tarjeta (columna "Cita agendada") llega con APPOINTMENTS en el Sprint 2.
- "Descargar reporte" no está; "Vista Lista" aparece deshabilitada.
- No está la tarjeta "Capacidad mensual" del menú: necesita eventos (Sprint 4).
- El selector de recinto y la búsqueda global de la barra aparecen deshabilitados (recintos llegan en el Sprint 2).
- Mi interpretación del "Pipeline estimado total": suma de presupuestos de los leads visibles que no están en Ganado ni Perdido.
- El texto mínimo es de 12 px (IV), aunque el mockup usa 11 px en algunas etiquetas.
- El verde de WhatsApp no se usa en el ícono de origen; IV lo reserva para los botones "Enviar por WhatsApp".

**Atajos técnicos conocidos** (marcados en el código con `shortcut:`):
- El token de sesión se guarda en `localStorage`. Antes de producción conviene pasarlo a una cookie httpOnly.
- El Kanban trae todos los leads del tenant y filtra en el navegador. Hay que paginar cuando pasen de unos 1,000.

**Pendientes para MrM** (en `docs/DECISIONES.md`):
- **Duración de cada sprint**: sigue abierto.
- **P-19:** qué forma tienen las "preferencias de ambientación" del lead (SRS §5). Por ahora es un JSON libre y opcional.
- **Tipo de evento y canal de origen** se guardan como texto libre, sin lista cerrada, porque ningún documento los enumera. El formulario sugiere Boda, XV Años y Corporativo, y WhatsApp, Web, Redes sociales y Referido. Si quieres una lista cerrada, se registra como propuesta.

**Seguridad:** el revisor automático marcó el `JWT_SECRET` por defecto y la base de datos expuesta. Ya está corregido: el secreto es obligatorio y los puertos quedan solo en `127.0.0.1`. Las credenciales `salon/salon` de PostgreSQL son solo para desarrollo local.

## 5. Qué sigue · Sprint 2 (PLAN_FASE1.md)
- **Catálogo** (`DECORATION_CATALOG` + SKU, unidad de cobro y "disponible en cotizador", DEC P-7/P-8) con su CRUD y permisos por rol. Pantalla **A08**.
- **Recintos** (`LOCATIONS` con PostGIS): alta y edición. Esto activa el selector de recinto de la barra superior.
- **Ficha del lead (A03)**: expediente, cambio de etapa, citas (`APPOINTMENTS`) y bitácora. El chat de WhatsApp queda como hueco hasta la Fase 3.
- Primeras pruebas automáticas de la interfaz (A03 y A08).
