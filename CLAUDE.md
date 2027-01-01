# Salón Studio · Sistema de Gestión de Eventos

## Regla número 1: los documentos son el esqueleto obligatorio
Todo se arma sobre estos dos documentos:

- `docs/Requerimientos_Tecnicos_Sistema_Eventos_Render_IA_v5.md`: **SRS v5.0** (técnico)
- `docs/Definicion_Operativa_Procesos_Journeys_Eventos_v1.md`: **Definición Operativa v1.0** (negocio)

(Los `.docx` originales están en la misma carpeta; los `.md` son conversiones fieles.)

**Lo que dicen los documentos no se omite, no se contradice y no se cambia.** Eso incluye la arquitectura, el modelo de datos, los endpoints, los flujos, la logística, los algoritmos y pipelines (por ejemplo el de IA: Depth-Map → SAM → Embedding Match → ControlNet + IP-Adapter → Upscaling), los recursos y tecnologías, las reglas de negocio, los criterios de calidad y el roadmap.

**Se permiten propuestas** que **agreguen o extiendan** sin contradecir el documento, siempre que estén registradas en `docs/DECISIONES.md` como *propuesta aprobada*. Ejemplo: el CRM puede tener más etapas, pero `NEW`, `QUALIFIED` y `WON` del SRS existen tal cual.

### Jerarquía cuando se contradicen
1. **SRS v5.0 manda** en todo lo técnico: arquitectura, stack, modelo de datos, endpoints, roadmap, enums.
2. **Definición Operativa v1.0** manda en flujos de negocio que el SRS no cubre.
3. **Propuestas aprobadas** (`docs/DECISIONES.md`): extienden, nunca reemplazan.

### Prohibido
- Contradecir u omitir algo de los documentos.
- Agregar funcionalidades que no estén en los documentos ni en `docs/DECISIONES.md`.
- Asumir lo que no está especificado: se registra como *pendiente* en `docs/DECISIONES.md` y se le pregunta a MrM.

## Frontend e identidad visual
- Los **mockups de Stitch** (`mockups-stitch/mockups/<pantalla>/screen.html` + `screen.png`) son la **base del frontend** y la **identidad visual actual**. Se recrean como componentes reales, fieles al mockup.
- Los tokens de diseño unificados están en `docs/IDENTIDAD_VISUAL.md`. Cada HTML de Stitch trae su propia paleta con ligeras variaciones: **manda IDENTIDAD_VISUAL.md**.
- Si un mockup muestra algo que contradice un documento, se recrea el diseño pero con el dato o comportamiento del documento.

## Stack (fijado)
| Pieza | Tecnología | Fuente |
|---|---|---|
| Arquitectura | Microservicios desacoplados: **Core API transaccional**, **Broker de WhatsApp**, **Pipeline de Inferencia IA en GPU** | SRS §1.1 |
| Microservicio IA | **Python + FastAPI + ControlNet + Stable Diffusion XL** (Depth-Map, Grounding DINO/SAM, IP-Adapter, Upscaling 2K/4K) | SRS §2.3 |
| Core API y Broker WhatsApp | **Python + FastAPI** | Decisión de MrM, 04/11/2026 (el SRS no lo especifica) |
| Base de datos | **PostgreSQL + PostGIS** (relacional; `geo_coordinates` con PostGIS) | SRS §4 |
| API | **OpenAPI 3.0.3 / Swagger**, rutas bajo `/api/v1/...`, título "Event, AI Visual Rendering & CRM API", versión 5.0.0 | SRS §5 |
| WhatsApp | **Meta Cloud API** | SRS §6 Fase 3 |
| Bot IA | **RAG**, dual-role (leads + invitados) | SRS §3, §6 Fase 3 |
| Croquis 2D | **Konva.js** en web | SRS §6 Fase 4 |
| Clientes | Portal Web + App Móvil | SRS §2.2, Operativo §1.1 |
| Frontend web | **Next.js + React + Tailwind CSS** (reutiliza directo las clases Tailwind de los mockups) + **react-konva** para el croquis | Propuesta (ver DECISIONES.md) |
| App móvil | **Expo / React Native** (cámara para QR y almacenamiento local para operar sin internet) | Propuesta (ver DECISIONES.md) |

## Roadmap (SRS §6): se trabaja en este orden
- **Fase 1 · Core Transaccional, CRM & Cotizaciones (Sprints 1-4)**: Multi-tenant, CRM de Leads (Kanban), catálogo de banquetes/servicios y cotizador PDF.
- Fase 2 · Motor de Ingesta Visual & Renderizado IA (Sprints 5-8)
- Fase 3 · Motor WhatsApp & Bot IA Conversacional Dual-Role (Sprints 9-11)
- Fase 4 · Diseñador 2D Layout Mapper & Check-in QR (Sprints 12-14) ← **ACTUAL** (`docs/FASE4_DISENO.md`)

No se empieza una fase sin terminar la anterior.

## Modelo de datos base (SRS §4 · Esquema v5.0)
Tablas: `LOCATION_PHOTOS`, `DECORATION_CATALOG`, `AI_RENDER_CACHE`, `LEADS`, `QUOTATIONS`, `EVENTS`, `LOCATIONS`, `GUESTS`, `INVITATIONS`, `BUSINESS_RULES`, con exactamente las claves y atributos de la tabla del §4. Los enums se respetan tal cual: `area_type` (MESAS/ENTRADA/PISTA), `stage` (NEW/QUALIFIED/WON), `lighting_preset` (WARM, AMBER, RGB_PARTY, NATURAL_DAY).

## Endpoints obligatorios (SRS §5)
- `POST /api/v1/locations/{id}/photos`
- `POST /api/v1/ai/render-decoration` (`location_photo_id` uuid, `selected_decoration_ids` string[], `lighting_preset` enum)
- `POST /api/v1/crm/leads`
- `POST /api/v1/webhooks/whatsapp`

## Criterios de calidad (Operativo §4)
Render < 4.0 s · RSVP por WhatsApp < 3 clics · QR legible en puerta sin depender de internet · alta fidelidad entre el render y la decoración real.

## Comandos
- `bash scripts/setup.sh`: deja todo listo desde un clon limpio, con o sin Docker (idempotente; el encabezado del script dice qué hace).
- `bash scripts/check.sh`: **el gate** (pytest de los tres servicios, lint, tipos y formato de la web, y tipos y pruebas de la app móvil). Debe pasar antes de detenerte.
- `bash scripts/check.sh full`: el gate más Playwright. Necesita Docker por el S3: corre en CI y en la PC de MrM, no en una VM.
- `cd /home/user/salon-studio && bash scripts/session-start.sh`: **lo primero en un hilo de claude.ai**, donde la sesión arranca fuera del repo y el hook SessionStart no corre.
- `bash scripts/deps.sh up|status`: solo PostgreSQL, Redis (y S3 con Docker).
- `bash scripts/lock.sh`: regenera los `requirements-dev.lock` tras cambiar un `requirements*.txt`; CI falla si no se hizo.
- Entorno de claude.ai/code: el campo "Setup script" lleva el contenido de `.claude/cloud/setup.sh`.
- `bash .claude/skills/verify-salon-studio/verify.sh up|doctor|down`: la app real para la skill `verify-salon-studio`.
- Una prueba suelta: `services/<servicio>/.venv/bin/python -m pytest <ruta>` (`.venv/Scripts/python.exe` en Windows).

## Cómo trabaja el agente (pstack)
- Cada tarea empieza con `/pstack:poteto-mode`, que elige el playbook. Diseño que cruza módulos o cambia un contrato: `/pstack:architect` antes del código. Bugs y lógica de dominio: `/pstack:tdd`. "¿Cómo funciona X?": `/pstack:how`.
- Subagentes del repo (`.claude/agents/`): `implementer` (features), `fixer` (bugs), `verifier` (vuelve a correr el gate en limpio, nunca el autor) y `reviewer` (zona roja: pagos, multi-tenant, migraciones, enlaces firmados, auth).
- Antes del commit: `/pstack:deslop` y `/pstack:no-comments`. Antes del PR, desde la sesión principal (un subagente no puede lanzar otros): `/pstack:thermos`. Con el PR abierto: el playbook Babysit de poteto-mode.
- **Gate del agente**: en la VM, `bash scripts/check.sh` en verde (y evidencia de `verify-salon-studio` si tocaste UI o una ruta); en el PR, CI en verde (`check.sh full`).
- Una tarea, una rama: la que asigna claude.ai (`claude/project-thread-<id>`) en un hilo, `agent/<id>-<slug>` un subagente, `agent/<slug>` una persona. `main` solo recibe PRs, y los une MrM. El PR lleva los apartados de `.github/pull_request_template.md`, no los de pstack.
- Los subagentes fijan su modelo en su frontmatter; `.claude/pstack-models.md` solo elige los modelos internos de pstack.
- Si una regla se repite a mano, se vuelve un enforcer (`/pstack:correct`) y entra a la tabla de abajo.

## Cómo se trabaja
- El recorrido completo, del pedido a la demo: `docs/FLUJO_DESARROLLO.md`.
- Cada cambio va con pruebas y con su referencia al documento (por ejemplo, `# SRS §4 LEADS`).
- Cada decisión que no esté en los documentos se registra en `docs/DECISIONES.md`.
- Commits pequeños y descriptivos en español.
- **Terminado** incluye la verificación en la app real: antes de detenerse en cada sprint se corre `bash .claude/skills/verify-salon-studio/verify.sh up`, las recetas de `features/` de las pantallas tocadas y `verify.sh down`, y se dice dónde quedó la evidencia (skill `verify-salon-studio`).

## Reglas que ya se cumplen solas (no las repitas a mano)
| Regla | La hace cumplir |
|---|---|
| Un fixer arregla un solo issue: prueba nueva primero, sin editar pruebas existentes, ≤ 250 líneas, sin tocar el esqueleto, dependencias ni migraciones existentes | `scripts/agent-scope.sh` (límites en `.claude/agents/fixer.md`) |
| CI corre el camino de la VM (sin Docker, `check.sh fast`) y el de Docker (`check.sh full`) | `.github/workflows/ci.yml`; que `main` lo exija depende de la protección de rama en GitHub |
| Todos prueban con las mismas versiones de Python | `services/*/requirements-dev.lock`, que instala `setup.sh`; `scripts/lock.sh --check` en CI |
| El agente no abre `.env` ni hace force-push o push a `main` en sus formas comunes (es una lista de patrones, no un candado) | `permissions.deny` en `.claude/settings.json` |
| Cada sesión de Claude abierta en la carpeta del repo arranca con el entorno listo y pstack instalado, o lo dice | `scripts/session-start.sh` (hook SessionStart) |
| Los enlaces públicos salen de `WEB_PUBLIC_URL`; en producción no se arranca con localhost | `services/core-api/tests/test_public_links.py` |
| Ninguna ruta `async def` usa la base: esperar un candado ahí congela la API entera | `services/core-api/tests/test_event_loop.py` |
| Fechas y horas en la zona del salón, nunca "UTC" ni la zona del navegador | `tests/test_timezone.py`; ESLint `no-restricted-syntax` en `apps/web` (usa `@/lib/format`) |
| Nada de `confirm()`/`alert()`: usa `useConfirm()` de `@/components/ConfirmDialog` | ESLint `no-alert`, `no-restricted-globals` |
| Cada campo con su etiqueta y cada botón con nombre accesible | ESLint `jsx-a11y` (recomendadas) y `local/button-name` |
| El token de un enlace firmado (`/propuesta`, `/anfitrion/acceso`, `/api/v1/public/...`) nunca llega a un log: sale como `•••`; sus páginas mandan `Referrer-Policy: no-referrer` | Filtro de `uvicorn.access` en core-api y broker, `apps/web/instrumentation.ts`; `apps/web/e2e/enlaces-firmados.spec.ts` (abre los enlaces y revisa los logs de los tres servidores) |
