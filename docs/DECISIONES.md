# Registro de decisiones

Todo lo que **no** dicen los documentos y que se decidió, se propuso o está pendiente.
Regla: las propuestas **agregan o extienden**; nunca contradicen ni quitan nada de los documentos.

## Decisiones
| Fecha | Tema | Decisión | Quién | Referencia |
|---|---|---|---|---|
| 04/11/2026 | Lenguaje del Core API y del Broker de WhatsApp | Python + FastAPI | MrM | El SRS solo fija FastAPI para la IA (§2.3) |
| 04/11/2026 | Jerarquía | SRS v5.0 manda en lo técnico; el Operativo v1.0 en los flujos de negocio que el SRS no cubre; las propuestas extienden | MrM | Hay contradicciones entre los documentos |
| 04/11/2026 | Rol de los documentos | Esqueleto obligatorio: arquitectura, datos, logística, algoritmos, recursos y roadmap salen de ahí | MrM | |
| 04/11/2026 | Mockups de Stitch | Son la base del frontend y la identidad visual actual; se recrean como componentes | MrM | `docs/IDENTIDAD_VISUAL.md` |

## Propuestas aprobadas (extienden los documentos)
| Fecha | Propuesta | Cómo respeta el documento |
|---|---|---|
| 04/11/2026 | **Etapas del CRM**: NEW, CONTACTED, APPOINTMENT, PROPOSAL_SENT, QUALIFIED, WON, LOST | NEW, QUALIFIED y WON del SRS §4 existen tal cual. Se agregan las intermedias y LOST (el Operativo §2.1 menciona citas y propuestas) |
| 04/11/2026 | **Render en dos niveles**: vista previa rápida y render en alta calidad | El render normal sigue cumpliendo la meta de < 4.0 s (Operativo §4, SRS §2.4). El de alta calidad usa el paso 5 del pipeline (Upscaling 2K/4K, SRS §2.3) |
| 04/11/2026 | **Leyenda "Representación ilustrativa generada con IA"** en renders y PDF | Complementa la "Fidelidad fotorrealista" (Operativo §4) sin cambiarla |
| 04/11/2026 | **Apartado tentativo de fecha (48 h)** antes del anticipo | El bloqueo definitivo sigue siendo con el anticipo (Operativo §2.3) |
| 04/11/2026 | **Paso del bot a un humano** | Extiende el bot dual-role (SRS §3) |
| 04/11/2026 | **Tablas adicionales** según se necesiten: TENANTS, USERS/ROLES, QUOTATION_ITEMS, PAYMENTS, TABLES/LAYOUTS, APPOINTMENTS | Las 10 tablas del Esquema v5.0 (SRS §4) se conservan con sus campos. Cada tabla nueva se registra aquí, citando qué requisito la necesita |
| 04/11/2026 | **Pantallas de estados vacíos y de error** | UX adicional; no cambia ningún flujo |
| 04/11/2026 | **Frontend web: Next.js + React + Tailwind + react-konva** | Konva.js es obligatorio (SRS §6 Fase 4); react-konva es Konva.js. Tailwind reutiliza los mockups |
| 04/11/2026 | **App móvil: Expo / React Native** | Cubre la "App Móvil" del SRS §2.2/§6 y el QR sin internet (Operativo §4) |
| 04/11/2026 | **Plan de la Fase 1** (`docs/PLAN_FASE1.md`) y **todas las propuestas P-1 a P-18** de la tabla de abajo, tal como están escritas | MrM aprobó todo ("Apruebo todo"). Cada una extiende el SRS sin quitar nada |
| 04/11/2026 | **Decisiones técnicas de la Fase 1** (SQLAlchemy + Alembic, JWT, 501 en endpoints de fases futuras, WeasyPrint) | Aprobadas junto con el plan |
| 04/11/2026 | **Sprint 1 aprobado** por MrM | `docs/AVANCE.md` |
| 04/11/2026 | **Duración de sprint: 1 semana.** Los 14 sprints del SRS §6 ≈ 14 semanas | Alineado con el roadmap de 12 semanas del Operativo §5 |
| 04/11/2026 | **P-19 resuelto.** `LEADS.ambiance_preferences` usa la forma del contrato de `/ai/render-decoration` (SRS §5): `{ location_photo_id?: uuid, selected_decoration_ids: string[], lighting_preset?: WARM\|AMBER\|RGB_PARTY\|NATURAL_DAY }`, validado con Pydantic | Reutiliza el contrato del SRS §5 tal cual; los dos campos que el SRS no marca como opcionales en el lead (`location_photo_id`, `lighting_preset`) lo son porque la foto y la luz se eligen en la Fase 2 |
| 04/11/2026 | **Listas cerradas.** `source` = WHATSAPP, WEB, REDES_SOCIALES (Operativo §2.1) + REFERIDO, MANUAL (extensión). `event_type` = BODA, XV_ANOS, CORPORATIVO, ANIVERSARIO, OTRO. Se migran los datos existentes | Operativo §2.1 nombra "redes sociales, página web o WhatsApp". `event_type` aplica a LEADS y a EVENTS (SRS §4 EVENTS.event_type) para que el evento herede el tipo del lead |
| 04/11/2026 | **EVENTS + `location_id` (FK LOCATIONS) + `tenant_id`**, con índice único (`location_id`, `event_date`) | Operativo §2.1 (disponibilidad del salón) y §2.3 ("el evento se bloquea en la agenda"). Sin recinto no se puede impedir que se crucen dos eventos. Los atributos del SRS §4 se conservan |
| 04/11/2026 | **DATE_HOLDS: apartado tentativo de 48 h** (`tenant_id`, `location_id`, `lead_id`, `hold_date`, `expires_at`, `status` ACTIVE/RELEASED/CONVERTED/EXPIRED). Índice único parcial (`location_id`, `hold_date`) cuando `status = ACTIVE` | Propuesta aprobada "Apartado tentativo (48 h)" + Operativo §2.3 (el bloqueo definitivo es con el anticipo, y entonces el apartado pasa a CONVERTED). El vencimiento y la liberación se programan en el Sprint 4 |
| 04/11/2026 | **Teléfono del lead en E.164** (México por defecto, +52) al crear y al editar, con aviso (no bloqueo) de posibles duplicados por (`tenant_id`, `phone`). Librería `phonenumbers` | Lo necesita el bot de WhatsApp de la Fase 3 (SRS §3, §6) para encontrar al lead por su número |
| 04/11/2026 | **Borrado de leads = archivado** (`archived_at`), solo rol ADMIN. Los archivados no salen en el Kanban; se pueden consultar por id | Operativo §2.6: el historial comercial se conserva para re-engagement |
| 05/11/2026 | **Sprint 2 aprobado.** Se aprueban tal cual las 12 categorías del catálogo, los estados de cita (SCHEDULED, CONFIRMED, DONE, CANCELLED) y la tabla LEAD_ACTIVITIES | Diseño del Sprint 2 (abajo) |
| 05/11/2026 | **Unidades de cobro: 6.** Se agregan POR_HORA (horas extra de salón, personal y barra libre) y POR_MESA (mantelería por mesa) | Operativo §3.1 (horas extra) · mockups A06/A08 (manteles por mesa) |
| 05/11/2026 | **LOCATIONS + aforo de banquete, aforo de cóctel, superficie (m²), largo y ancho (m)** | Operativo §1.1 ("capacidades"), §2.4 (croquis con "medidas métricas reales") y §3.1 (tolerancia de aforo). Mockup A09 |
| 05/11/2026 | **Pruebas E2E con base propia** (`salon_e2e`, se recrea en cada corrida) en lugar de la base de desarrollo | Aislamiento de pruebas |
| 05/11/2026 | **Insumos del catálogo: borrar = archivar** (soft delete) | El Sprint 3 los usa en cotizaciones |
