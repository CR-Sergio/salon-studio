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

## Pendientes (preguntar a MrM)
- Duración de cada sprint (el SRS habla de sprints; el Operativo de semanas).

### Fase 1: pendientes P-1 a P-18 (✅ propuestas APROBADAS por MrM el 04/11/2026)
| # | Tema | Qué falta definir | Propuesta aprobada |
|---|---|---|---|
| P-1 | Campos extra de LEADS | SRS §4 solo da `first_name, phone, stage, budget`. El Kanban (A02) y la ficha (A03) muestran apellido/pareja, correo, tipo de evento, fecha tentativa, invitados, recinto preferido, canal de origen, responsable, puntuación y próxima acción. Op §2.1 pide fecha, tipo, aforo y presupuesto | Agregar esas columnas a LEADS sin tocar las 4 del SRS |
| P-2 | `tenant_id` en LOCATIONS | SRS §4 no le pone FK de tenant, pero sin ella no hay aislamiento multi-tenant. QUOTATIONS, EVENTS, GUESTS, etc. heredan el tenant por sus FK | Agregar `tenant_id` a LOCATIONS; las demás tablas se filtran por su cadena de FK |
| P-3 | Roles de USERS | Op §1.1 define 4 actores; el Invitado no usa el portal | `ADMIN` (Gerente), `SALES` (Ejecutivo/Planner), `HOST` (Anfitrión) |
| P-4 | Login por tenant | Cómo se identifica el tenant al iniciar sesión | Correo único global + contraseña, token JWT con `tenant_id`; sin subdominios en la Fase 1 |
| P-5 | Lead Scoring | Op §2.1 lo pide, pero no dice cómo se calcula (A03 muestra "94/100 · temporada alta + presupuesto alto + respondió en <5 min") | Fase 1: puntuación guardada y editable a mano; cálculo automático cuando se definan los criterios |
| P-6 | Mover un lead a WON a mano | Op §2.3: pasa a GANADO al pagar el anticipo | En el Kanban solo se llega a WON registrando el anticipo |
| P-7 | Catálogo de banquetes y servicios | SRS §6 dice "catálogo de banquetes/servicios"; SRS §4 solo tiene DECORATION_CATALOG. A06 cotiza renta, menú, barra y logística | Usar DECORATION_CATALOG con categorías de banquete y servicios (sin tabla nueva) |
| P-8 | Campos de A08 fuera del SRS | SKU, stock, variantes de acabado con sobreprecio, unidad de cobro, "disponible en cotizador", estado "En inspección" | Fase 1: SKU, unidad de cobro y "disponible en cotizador". Stock y variantes, más adelante |
| P-9 | Parámetros de reglas fuera del SRS | BUSINESS_RULES solo tiene `deposit_percentage` y `cancellation_policy_json`. Op §3.1/§2.2 y A07 piden 2.º pago y liquidación, tolerancia de aforo, costo por excedente, horas extra, volumen, recargo festivo, cupones, vigencia y apartado de 48 h | Columnas o JSON adicionales en BUSINESS_RULES y una tabla COUPONS |
| P-10 | Valores de `QUOTATIONS.status` | SRS §4 no los enumera | DRAFT, SENT, ACCEPTED, EXPIRED, REJECTED |
| P-11 | Impuestos | Ningún documento habla de IVA; A06/A07 muestran IVA 16% | Tasa configurable por tenant |
| P-12 | Moneda | Los documentos no la fijan; los mockups usan MXN | MXN fija en la Fase 1 |
| P-13 | Cupón y descuento por volumen juntos | A07 dice que los cupones no se acumulan entre sí; no aclara si se suman al descuento por volumen | Que no se acumulen: se aplica el mayor |
| P-14 | Historial de versiones de reglas (A07) | No está en los documentos | Dejarlo fuera de la Fase 1 |
| P-15 | Enlace web de la propuesta para el cliente | Op §2.2/§2.3: el cliente ve y acepta desde el portal. ¿Va en la Fase 1 o junto con el portal del anfitrión (B04)? | Fase 1: PDF y aceptación registrada por el ejecutivo; enlace público después |
| P-16 | Pago del anticipo | Op §2.3: "pago del anticipo" desde el portal. No hay pasarela definida | Fase 1: el ejecutivo registra el pago a mano ("Registrar anticipo", A03) |
| P-17 | Calendario A04 | IV lo marca como "1 (base)" | Fase 1: solo la validación de fechas bloqueadas, sin la pantalla A04 |
| P-18 | Etapas del mockup A03 | A03 trae otras 5 etapas ("Contacto inicial… Contrato cerrado") | Usar las 7 de DEC (ya aprobadas); se recrea el diseño con esos datos |

### Nuevos pendientes del Sprint 1
| # | Tema | Qué falta definir | Qué se hizo mientras tanto |
|---|---|---|---|
| P-19 | "Preferencias de ambientación" del lead | SRS §5 dice que `POST /crm/leads` "vincula preferencias de ambientación y presupuesto", pero no dice qué forma tienen | Columna `LEADS.ambiance_preferences` (JSONB, opcional, sin estructura fija). Cuando se defina la forma (por ejemplo, ids de DECORATION_CATALOG + preset de luz) se valida |
| P-20 | Puerto de PostgreSQL en desarrollo | Tu Windows ya tiene un PostgreSQL 17 en el 5432 | El contenedor PostGIS se publica en el **5433** del host. Solo afecta al entorno local |

## Decisiones técnicas de implementación (Fase 1, ✅ aprobadas)
| Tema | Propuesta | Por qué |
|---|---|---|
| ORM y migraciones | SQLAlchemy 2 + Alembic | Pedido por MrM en el arranque del Sprint 1 |
| Autenticación | JWT (contraseña con hash bcrypt/argon2) | FastAPI no trae sesiones; JWT es el estándar |
| Endpoints no implementados del SRS §5 | Se declaran en el OpenAPI y responden 501 hasta su fase | Contrato completo desde el día 1 sin adelantar fases |
| Generación de PDF | WeasyPrint (HTML → PDF) | Reutiliza el diseño de A06 |
