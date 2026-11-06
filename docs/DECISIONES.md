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
| 05/11/2026 | **Sprint 3 aprobado** | `docs/AVANCE.md` |
| 05/11/2026 | **P-21 resuelto.** El descuento por volumen se aplica a los conceptos que se cobran por persona: categorías **BANQUETE y BEBIDAS** por defecto; sigue siendo configurable en A07. El cupón sigue sobre el subtotal | Operativo §2.2 ("descuento por volumen de invitados"; la renta no depende de los invitados) |
| 05/11/2026 | **Vigencia de cotización: 7 días por defecto** | Operativo §2.2 ("ej. 7 días"). El documento gana sobre el mockup A07 (15 días) |
| 05/11/2026 | **Días festivos calculados por año.** Los de la Ley Federal del Trabajo (art. 74) + 31 de diciembre se calculan al vuelo para el año de la fecha del evento. Cada salón agrega fechas propias, recurrentes cada año (MM-DD) o de una sola vez (AAAA-MM-DD), y puede quitar festivos de ley que no le apliquen | Corrige la lista fija de dos años, que fallaba en 2028+ y envejecía. Operativo §2.2 (recargo por fecha festiva) |
| 05/11/2026 | **Pagos con plazo vencido al cotizar:** si la fecha del 2.º pago o de la liquidación ya pasó (evento muy próximo), vence hoy y se marca en la cotización | Operativo §3.1 (esquema de pagos) |
| 05/11/2026 | **Proceso:** los archivos de `docs/` se editan con cambios puntuales, nunca con reescrituras completas por script, y se revisa su diff antes de cada commit | Corrección tras el borrado accidental del commit 1270ace |
| 05/11/2026 | **Sprint 4 aprobado y Fase 1 cerrada.** Se aprueba tal cual el "Diseño del Sprint 4" (abajo) | `docs/AVANCE.md` · SRS §6 Fase 1 |
| 05/11/2026 | **Zona horaria por tenant** (por defecto `America/Mexico_City`) y una sola función "hoy del tenant" en lugar de `date.today()` (que en Docker es UTC). La usan la vigencia de propuestas, la fecha de pagos, los cupones, el esquema de pagos y el dashboard. `paid_at` no puede estar en el futuro | Corrección antes de la Fase 2: en México (UTC-6), después de las 18:00 el servidor ya estaba en "mañana" |
| 06/11/2026 | **Corrección de zona horaria y plan de la Fase 2 aprobados** (`docs/PLAN_FASE2.md`) | — |
| 06/11/2026 | **P-22 · Dos procesamientos de IA completos e intercambiables** desde el panel del super admin. **LOCAL**: la GTX 1660 de 6 GB de MrM, en el contenedor `ai-pipeline` con acceso a GPU (el que se usa por ahora), con modelos cargados de uno en uno y VRAM liberada entre pasos, CPU offload en SDXL y VAE `madebyollin/sdxl-vae-fp16-fix` (o fp32). **CLOUD_RUNPOD**: RunPod Serverless completo (imagen del worker con el mismo pipeline y las mismas versiones de modelos, handler y cliente en `ai-pipeline`), probado con simulaciones y documentado en `docs/GUIA_GPU_NUBE.md`. Una sola interfaz de proveedor (con espacio para otros como Modal); configuración en base de datos y cambio en caliente: los trabajos en curso terminan en su proveedor y los nuevos usan el activo | Decisión de MrM · SRS §1.1, §2.3 |
| 06/11/2026 | **Panel "Procesamiento IA" del PLATFORM_OWNER**: proveedor activo global; opcional por tenant; credenciales de la nube cifradas en reposo (llave en `.env`) y siempre enmascaradas; "Probar conexión" obligatoria antes de activar; respaldo automático opcional; estado y métricas (promedio, p50, p95 por proveedor y nivel); "Benchmark"; historial de cambios | Decisión de MrM |
| 06/11/2026 | **Meta < 4.0 s: PENDIENTE** hasta medirla con un proveedor capaz. Con la GPU local no se cumple. Se guardan siempre los tiempos reales (`generation_time_ms`) y el proveedor de cada render; la web muestra progreso y no se bloquea | SRS §2.4 · Op §4 · decisión de MrM |
| 06/11/2026 | **P-23:** vista previa con **SDXL-Lightning** (licencia comercial), **no** SDXL-Turbo (su licencia no permite uso comercial sin acuerdo). Alta calidad con SDXL completo | Decisión de MrM · SRS §2.3 |
| 06/11/2026 | **P-30:** se aceptan JPEG, PNG, WebP **y HEIC** (fotos de iPhone), que se convierte al subirlo | Decisión de MrM |
| 06/11/2026 | **P-24 a P-29, P-31 y P-32 aprobados** tal como están en `docs/PLAN_FASE2.md` §4. Por P-28, `area_type` = MESAS, ENTRADA, PISTA (SRS §4, tal cual) + **JARDIN** | Plan de la Fase 2 |
| 06/11/2026 | **Módulos contratables (extensión aprobada; no quita nada de los documentos).** Rol **PLATFORM_OWNER** (por encima de los tenants, sin salón) con panel propio para crear tenants, asignar módulos y límites, ver consumo y administrar el procesamiento IA. Módulos por tenant según el SRS §6: CORE (siempre), AMBIENTACION_IA, WHATSAPP_COMERCIAL, WHATSAPP_INVITADOS, CROQUIS_2D, CHECKIN_QR. Límites por tenant: renders/mes, usuarios, recintos y mensajes de WhatsApp/mes, con registro de consumo. Protección en 3 capas: backend (`require_module` → 403 `MODULE_NOT_ENABLED`), web (menú y pantallas según `/me`) y microservicios (rechazan trabajos sin el módulo). Degradación limpia: apagar un módulo no borra datos. "Funciones en desarrollo" = banderas globales por entorno, separadas de lo contratado. Los tenants demo quedan con todos los módulos y el proveedor LOCAL. El ADMIN del salón no cambia sus módulos ni el proveedor | Decisión de MrM · va al inicio del Sprint 5 |
| 06/11/2026 | **Sprint 5 aprobado** y **P-33 aprobado**: SeaweedFS para el almacenamiento S3 de **desarrollo**; producción sigue P-24 (R2 o S3) | Revisión de MrM del Sprint 5 |
| 06/11/2026 | **Vocabulario de segmentación según la zona** (`area_type`) de la foto. Lo que no corresponde a la zona no se busca. **MESAS**: mesa, mantel/superficie de mesa, silla, vajilla y cristalería, piso, fondo. **PISTA**: pista, escenario, piso, fondo. **ENTRADA**: arco, entrada/puerta, piso, fondo. **JARDIN**: pasto/piso, mesa, silla, carpa, fondo/vegetación. Se admiten fotos ya decoradas ("con distribución base", SRS §2.1) | Prueba con foto real de MrM · SRS §2.1, §2.3 |
| 06/11/2026 | **Umbral de confianza por clase, configurable.** Se guarda la confianza de cada detección y A09 la muestra ("silla 82%"); lo que queda debajo del umbral de su clase no se marca | Prueba con foto real de MrM |
| 06/11/2026 | **Calidad de máscara:** una máscara de SAM por cada caja (cada silla por separado) y luego la unión por clase; limpieza de huecos (cierre morfológico y relleno de agujeros pequeños); objetos delgados (sillas Chiavari) detectados y recortados a mayor resolución; traslapes resueltos por prioridad **vajilla > mantel > mesa > silla > piso > fondo** | Prueba con foto real de MrM |
| 06/11/2026 | **"fondo" (pared, muro, vegetación) es zona PROTEGIDA**: el render del Sprint 6 nunca lo modifica | SRS §1.1 ("sin alterar la arquitectura real del espacio") · SRS §2.3 ("sin alterar las dimensiones estructurales") |
| 06/11/2026 | **Corrección manual en A09 (extensión aprobada):** el ADMIN desactiva una clase mal detectada en una foto ("esto no es una pista") y vuelve a procesarla. El editor de máscaras con pincel queda pendiente | Decisión de MrM |
| 06/11/2026 | **Vista "Máscaras" de A09** con leyenda de colores por clase e interruptor para ver cada clase por separado | Decisión de MrM |
| 06/11/2026 | **Medición de máscaras:** un script corre el pre-proceso sobre `datos/fotos-reales/<zona>/` y genera un reporte visual en `datos/reportes/`, con IoU por clase si hay máscaras marcadas a mano en `datos/fotos-reales/<zona>/etiquetas/`. `datos/` no se sube a git (fotos de un cliente) | Decisión de MrM |
| 06/11/2026 | **Máscaras v2 aprobadas.** Respaldo en GitHub: repositorio **privado** `CR-Sergio/salon-studio` con `main` | Revisión de MrM |
| 06/11/2026 | **P-34 aprobado · traslapes por profundidad:** donde se traslapan objetos distintos gana el más cercano a la cámara según el mapa de profundidad. El orden fijo (vajilla > mantel > mesa > silla > piso > fondo) se usa solo cuando la diferencia de profundidad es pequeña (un objeto encima de otro, como la vajilla sobre el mantel) | Decisión de MrM · SRS §2.3 paso 1 |
| 06/11/2026 | **Siluetas completas:** los huecos dentro de la silueta de un objeto (entre las varillas del respaldo) se quedan en su máscara, a propósito. Al reemplazar un objeto se repinta su silueta completa **ampliada unos pixeles**, para que no queden "fantasmas" del objeto anterior. **"Fondo" está protegido solo fuera** de las siluetas de los objetos que se reemplazan | Decisión de MrM · SRS §1.1, §2.3 |
| 06/11/2026 | **IoU:** se calcula cuando haya más fotos reales con etiquetas; no bloquea el Sprint 6 | Decisión de MrM |
| 06/11/2026 | **Caché de renders (Sprint 6, AI_RENDER_CACHE · SRS §4):** la llave es un hash de foto + versión de sus máscaras + insumos en orden canónico + `lighting_preset` + nivel + versiones de los modelos. Un acierto responde al instante y **no consume cuota** | Decisión de MrM para el Sprint 6 |

## Pendientes (preguntar a MrM)
- **Cancelación de un evento confirmado.** Flujo para cancelar un EVENT con reembolso según `cancellation_policy_json` (Operativo §3.1: >90 días 80%, 30-90 días 50%, <30 días 0%). El motor ya calcula el porcentaje (`pricing.refund_percentage`), pero ningún sprint del SRS §6 incluye el flujo. MrM decide dónde entra.
- ~~**Fase 2 · P-22 a P-32**~~ ✅ resueltos el 06/11/2026 (ver Propuestas aprobadas).
- ~~**Fase 2 · zona "Jardines y Zonas Exteriores".**~~ ✅ resuelto por P-28: se agrega `JARDIN` a `area_type`.
- **Meta de render < 4.0 s (SRS §2.4, Op §4):** sin medir con un proveedor capaz. No se marca como cumplida hasta medirla.
- ~~**P-33**~~ ✅ aprobado el 06/11/2026 (ver Propuestas aprobadas).
- **P-33 · Almacenamiento S3 de desarrollo (Sprint 5).** P-24 dice MinIO, pero MinIO ya no publica imágenes de Docker: Docker Hub y quay.io piden acceso (verificado el 05/11/2026). Mientras MrM decide, `docker-compose` usa **SeaweedFS 4.50** (Apache-2.0, compatible con S3, privado con llaves y URLs firmadas). El código solo usa la API S3 (boto3), así que cambiarlo es tocar `docker-compose.yml`. Producción sigue P-24 (R2 o S3). Propuesta: aprobar SeaweedFS para desarrollo.
- ~~**P-34**~~ ✅ aprobado el 06/11/2026 (ver Propuestas aprobadas).
- **P-34 · Traslape mesa/silla (límite visto en la foto real).** Con la prioridad aprobada (mesa > silla), donde la máscara de la mesa se pasa al cojín de una silla de enfrente, ese pedazo queda como mesa. Propuesta: en los traslapes entre objetos, que gane el que está más cerca de la cámara según el mapa de profundidad que ya se calcula, y dejar la prioridad para los empates (vajilla sobre mantel sobre mesa). No se aplicó: contradice el orden aprobado.
- **P-35 · Elementos que se AGREGAN, no se reemplazan (Sprint 6).** El render de vista previa reemplaza lo que ya hay en la foto (sillas, mantel, vajilla, pista…). Los centros de mesa, los arreglos florales y otros elementos que no existen en la foto vacía necesitan otra técnica: dibujar una zona nueva sobre la mesa y generar ahí el objeto. Propuesta: Sprint 7, con una máscara "encima de la mesa" calculada con la profundidad y la silueta de la mesa. Mientras tanto la respuesta lo avisa.
- **Validar la detección con fotos reales.** Los tiempos de la GTX 1660 se midieron con una imagen sintética de 12 MP (no hay fotos de salones en el proyecto). Falta subir fotos reales de los salones para revisar qué tan bien reconoce mesas, piso, sillas, pista y arcos.

### Pendientes antes de producción (MrM, 06/11/2026)
- **Verificación en dos pasos (TOTP)** para el PLATFORM_OWNER.
- **Token de sesión en cookie httpOnly** en lugar de `localStorage` (hoy marcado como atajo en `apps/web/lib/api.ts`).
- **Almacenamiento R2 o S3** (P-24) alcanzable desde internet, con bucket privado.
- **Cuenta de RunPod y prueba real** del proveedor CLOUD_RUNPOD (`docs/GUIA_GPU_NUBE.md`).
- **Cancelación de eventos con reembolso** según `cancellation_policy_json` (ver arriba).
- **Editor de máscaras con pincel** en A09 (la corrección por clase ya está aprobada).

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
| P-8 | Campos de A08 fuera del SRS (unidades de cobro: ver la decisión del 05/11/2026) | SKU, stock, variantes de acabado con sobreprecio, unidad de cobro, "disponible en cotizador", estado "En inspección" | Fase 1: SKU, unidad de cobro y "disponible en cotizador". Stock y variantes, más adelante |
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
| ~~P-19~~ ✅ | "Preferencias de ambientación" del lead (resuelto arriba) | SRS §5 dice que `POST /crm/leads` "vincula preferencias de ambientación y presupuesto", pero no dice qué forma tienen | Columna `LEADS.ambiance_preferences` (JSONB, opcional, sin estructura fija). Cuando se defina la forma (por ejemplo, ids de DECORATION_CATALOG + preset de luz) se valida |
| P-20 | Puerto de PostgreSQL en desarrollo | Tu Windows ya tiene un PostgreSQL 17 en el 5432 | El contenedor PostGIS se publica en el **5433** del host. Solo afecta al entorno local |

### Diseño del Sprint 2 (derivado de los documentos; MrM lo revisa al cierre del sprint)
| Tema | Diseño | De dónde sale |
|---|---|---|
| Categorías de DECORATION_CATALOG | Decoración (SRS §2.2): MANTELERIA_TEXTILES, SILLERIA_MOBILIARIO, VAJILLA_CRISTALERIA, DISENO_FLORAL, ILUMINACION. Zonas (SRS §2.1): PISTA_ESCENARIO, ENTRADA_RECEPCION, EXTERIORES. Banquete y servicios (P-7, secciones de A06): RENTA_RECINTO, BANQUETE, BEBIDAS, LOGISTICA_PERSONAL | SRS §2.1, §2.2, A06, P-7 |
| Unidad de cobro (P-8) | POR_EVENTO, POR_PERSONA, POR_PIEZA, POR_SERVICIO | Unidades que muestran A06 ("1 evento", "220 pax", "220 pzas", "1 servicio") y A08 ("por silla", "/ mantel") |
| SKU (P-8) | Texto libre, único por tenant | A08 |
| Fotos del catálogo | `texture_sample_url` (SRS §4) es una URL; la subida de archivos llega con el almacenamiento de imágenes de la Fase 2 | SRS §6 Fase 2 |
| APPOINTMENTS (tabla aprobada) | `tenant_id`, `lead_id`, `location_id?`, `title`, `scheduled_at`, `status` SCHEDULED/CONFIRMED/DONE/CANCELLED, `notes`, `created_by` | Operativo §2.1 (agendar y confirmar cita); A03 "Citas y Degustaciones" |
| LEAD_ACTIVITIES (tabla nueva) | Bitácora automática del lead: alta, edición, cambio de etapa, citas y archivado | A03 "Bitácora de actividad"; Operativo §2.6 (historial comercial) |
| Recinto activo de la barra superior | Filtra el Kanban por recinto preferido del lead; se guarda en el navegador | IV (barra superior con selector de recinto) |

### Diseño del Sprint 3 (derivado de los documentos; MrM lo revisa al cierre del sprint)
| Tema | Diseño | De dónde sale |
|---|---|---|
| Parámetros de BUSINESS_RULES (P-9) | Se conservan `deposit_percentage` y `cancellation_policy_json` (SRS §4) y se agregan columnas: 2.º pago (% y días antes), liquidación (% y días antes), horas de apartado tentativo, días de vigencia, tolerancia de aforo (%), costo por persona excedente, tramos de descuento por volumen, categorías a las que aplica, recargo por fecha festiva (%), fechas festivas e IVA (%). Una fila por tenant | Operativo §2.2, §3.1 · A07 · P-9, P-11 |
| `cancellation_policy_json` | Lista de tramos `{min_days_before, refund_percentage}`; se usa el primer tramo cuyo mínimo se cumple. Default: ≥91 días 80%, ≥30 días 50%, ≥0 días 0% | Operativo §3.1 (">90 días 80%; 30-90 días 50%; <30 días 0%") |
| COUPONS (tabla aprobada en P-9) | Código único por tenant (en mayúsculas), %, vigencia, usos máximos, activo. Los usos se cuentan por cotizaciones que lo tienen aplicado (sin contador que se desincronice) | Operativo §2.2 · A07 |
| Horas extra y desalojo tardío | Son insumos del catálogo con unidad POR_HORA / POR_EVENTO; A07 los muestra y enlaza al catálogo | DEC "Unidades de cobro: 6" · Operativo §3.1 |
| QUOTATIONS (extensión) | Se conservan `quote_number, subtotal, discount_amount, total, status` (+ `lead_id`). Se agregan `tenant_id`, fecha del evento, invitados, recinto, cupón, recargo, IVA, vigencia y fechas de alta/cambio. Folio `COT-0001` consecutivo por tenant | SRS §4 · A06 |
| QUOTATION_ITEMS (tabla aprobada) | Concepto del catálogo con **copia** del nombre, categoría, unidad y precio al momento de cotizar (si el catálogo cambia, la cotización no). Solo insumos activos y disponibles en cotizador | Operativo §2.2 ("consumiendo el catálogo activo") |
| Cálculo | Subtotal = Σ cantidad × precio. Descuento = el mayor entre volumen y cupón (P-13). Recargo festivo sobre los conceptos de RENTA_RECINTO. IVA sobre (subtotal − descuento + recargo). Redondeo a centavos, mitad hacia arriba | Operativo §2.2, P-11, P-13 · A06 · A07 |
| Edición | Solo en DRAFT; los demás estados llegan en el Sprint 4. Los borradores se recalculan con las reglas vigentes | P-10 · A07 ("se sincronizarán las cotizaciones pendientes de firma") |
| Valores iniciales de las reglas | 30/40/30 a 90 y 15 días, 48 h de apartado, 7 días de vigencia, +5% de tolerancia (Operativo); $1,150 por excedente, volumen 150+ −5% y 200+ −8%, 20% festivo (A07); IVA 16% (P-11) | Operativo §2.2, §3.1 · A07 |
| Días festivos | ~~Lista fija del año en curso y el siguiente~~ → reemplazado el 05/11/2026 por el cálculo por año (ver Propuestas aprobadas) | A07 · Operativo §2.2 |

### ~~Pendiente~~ P-21 · bases de cálculo (✅ resuelto el 05/11/2026: BANQUETE + BEBIDAS, ver arriba)
Los mockups no coinciden y los documentos no lo dicen:
- **Descuento por volumen:** A07 dice "sobre el precio de cubierto de banquete"; A06 lo aplica a renta + banquete + barra. Se dejó **configurable por categorías** en las reglas, con BANQUETE por defecto (A07, que es la pantalla de configuración).
- **Cupón:** se aplica sobre el subtotal de conceptos.
- **Cantidad sugerida por mesa:** el cotizador sugiere 1 mesa por cada 10 invitados (A06: 22 manteles para 220; A09: "mesas redondas de 10 pax"); el ejecutivo la cambia.

### Diseño del Sprint 4 (✅ aprobado por MrM el 05/11/2026)
| Tema | Diseño | De dónde sale |
|---|---|---|
| Enviar propuesta | DRAFT → SENT. Pide conceptos, fecha y recinto. **Congela el desglose** (`breakdown_json`) y fija la vigencia desde hoy. El lead pasa a PROPOSAL_SENT si estaba en NEW, CONTACTED o APPOINTMENT | Operativo §2.2 · P-10, P-15 |
| Vencimiento de la propuesta | Una cotización SENT con la vigencia pasada se marca EXPIRED al consultarla o al intentar aceptarla | Operativo §2.2 ("vigencia parametrizada") |
| Aceptación | SENT y vigente → ACCEPTED; la registra el ejecutivo | Operativo §2.3 · P-15 |
| Apartado de 48 h | Botón "Apartar fecha" en la cotización (DRAFT o SENT): crea un DATE_HOLD ACTIVE de recinto + fecha que vence en las horas de las reglas. Aplica las notas aprobadas: vencimiento perezoso y validación cruzada con EVENTS | DEC apartado tentativo · Operativo §2.3 |
| PAYMENTS (tabla aprobada) | `tenant_id`, `quotation_id`, `kind` (DEPOSIT/SECOND/FINAL), `amount`, `paid_at`, `notes`, `registered_by`. Solo sobre una cotización ACCEPTED; lo pagado no puede pasar del total | P-16 · Operativo §2.3, §3.1 |
| Anticipo → evento | Cuando lo pagado alcanza el anticipo del esquema congelado: se crea el EVENT (título = nombre del lead, tipo del lead, fecha, `max_capacity` = invitados, recinto), el apartado del lead pasa a CONVERTED y el lead a WON. Respeta "un evento por recinto por día" y no pisa apartados ACTIVE de otro lead | Operativo §2.3 · P-6 · notas del Sprint 4 |
| Dashboard A01 | **Leads activos**: no archivados ni en WON/LOST (+ altas de los últimos 7 días). **Tasa de conversión**: WON / (WON + LOST); la meta del 30% es solo referencia visual (A01). **Eventos del mes** por tipo. **Ingresos por anticipos**: pagos DEPOSIT del mes contra el mes anterior. **Próximos eventos** con su estado de pago. **Pagos vencidos o próximos (7 días)** según el esquema congelado menos lo pagado | A01 · Operativo §2.3, §3.1 |
| Fuera del Sprint 4 | "Capacidad mensual" del menú (A01): ningún documento define cómo se calcula. "Enviar recordatorio" de A01: es por WhatsApp (Fase 3) | A01 · SRS §6 |

### Decisiones técnicas del Sprint 5 (derivadas del plan aprobado; MrM las revisa al cierre del sprint)
| Tema | Decisión | De dónde sale |
|---|---|---|
| Cola y mensajes | Redis con contraseña (solo `127.0.0.1`). Cada trabajo va firmado con HMAC (`INTERNAL_SECRET`) y vence en 6 h. ai-pipeline reporta RUNNING/DONE/FAILED firmado y con el `job_id` dentro de lo firmado; core-api solo acepta resultados de trabajos en curso. La versión de credenciales probada sale de `ai_jobs.payload`, no del reporte | SRS §2.4 · revisión de seguridad |
| Credenciales en tránsito | Las credenciales de RunPod viajan cifradas (el mismo token Fernet de la base) y solo ai-pipeline las descifra; ambos comparten `AI_CREDENTIALS_KEY` | P-22 · revisión de seguridad |
| Modelos exactos | `depth-anything/Depth-Anything-V2-Small-hf`, `IDEA-Research/grounding-dino-tiny`, `facebook/sam2.1-hiera-tiny` (los tres Apache-2.0), con su revisión fija en `services/ai-pipeline/app/pipeline/models.lock.json`; `transformers` 4.57.1; fp32 (las GTX 16xx fallan en fp16). Imagen base `pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime`, igual en LOCAL y RunPod | P-31 · P-22 |
| Salidas del pre-proceso | `depth.png` (Z-buffer de 16 bits), `depth_preview.png`, `segmentation.png` (mapa de etiquetas: 0 fondo, 1 mesa, 2 piso, 3 silla, 4 pista, 5 arco) y `overlay.jpg`, en `tenants/{t}/locations/{l}/photos/{p}/`. `depth_map_url` y `segmentation_url` guardan `s3://bucket/llave`; se ven con URLs firmadas de 15 min | SRS §2.3 · Plan Fase 2 |
| Normalización de fotos | Se guarda un JPEG nuevo sin metadatos (sin GPS), con la orientación corregida. Tope de 50 MP al leer y de 4096 px en el lado largo al guardar (la salida máxima del SRS §2.3 es 4K) | P-30 |
| LOCATION_PHOTOS | Además de P-27: `archived_at` (el plan pide archivar una foto ya usada en renders) y `created_at`. Una foto se considera usada si un `AI_RENDER_CACHE` la referencia en `selected_items_json.location_photo_id` (lo llenará el Sprint 6) | Plan Fase 2 Sprint 5 |
| Foto fallida | La tarjeta muestra "Rehacer foto" y se quita y se vuelve a subir; no hay botón de reprocesar | Mockup A09 |
| `POST /internal/preprocess` | ai-pipeline lo expone (lo lista el plan) y acepta el mismo mensaje firmado de la cola; la vía normal es la cola | Plan Fase 2 Sprint 5 |
| Panel del PLATFORM_OWNER | No hay mockup de Stitch para este panel: se armó con los tokens de `IDENTIDAD_VISUAL.md` | DEC módulos contratables |
| Máscaras v2: configuración | `services/ai-pipeline/app/pipeline/vocabulary.json`: vocabulario por zona, umbral, prioridad, color y limpieza por clase (es el "configurable" del umbral). Sus cambios llegan a LOCAL y a RunPod con la imagen; el hash del archivo va en cada resultado (`vocabulary_version`) | DEC 06/11/2026 |
| Máscaras v2: detección | Grounding DINO hace **una pasada por clase** (en lotes de 2: con 6 a la vez la GTX 1660 se queda sin memoria). Con todas las clases en un solo prompt el modelo mezcla frases ("table tablecloth table top") y la mesa completa salía como mantel. "Mantel" busca solo *tablecloth*: una mesa sin mantel cuenta como mesa | Prueba con la foto real |
| Máscaras v2: SAM | Sillas: recorte con margen y la más completa de sus 3 máscaras (con una caja, SAM a veces da el marco sin el cojín). Mesa: la más completa sobre la foto completa. Vajilla y mantel: una máscara por pieza. Superficies (piso, fondo, pista, carpa): unión de sus máscaras confiables. Se descarta la máscara que se sale de su caja | Prueba con la foto real |
| Mapa de clases en A09 | El navegador lee el mapa de etiquetas (URL firmada con CORS) y pinta cada clase en un `canvas`; no hace falta un archivo por clase | DEC 06/11/2026 |
| Fotos procesadas antes | Las que se procesaron con la versión anterior no tienen confianza por clase; A09 pide volver a procesarlas | — |
| Puertos de desarrollo | ai-pipeline en el **8002** del host (el 8001 lo usa la API de E2E), almacenamiento en el 8333, Redis en el 6379; todos ligados a `127.0.0.1` | Entorno local |

### Decisiones técnicas del Sprint 6 (derivadas del plan y de las decisiones del 06/11/2026; MrM las revisa al cierre)
| Tema | Decisión | De dónde sale |
|---|---|---|
| Modelos del render | SDXL base 1.0 (textos, tokenizers, scheduler) + UNet **SDXL-Lightning 4 pasos** + VAE `madebyollin/sdxl-vae-fp16-fix` + `diffusers/controlnet-depth-sdxl-1.0-small` + IP-Adapter `ip-adapter_sdxl_vit-h` (codificador CLIP ViT-H) + SigLIP base para los embeddings. Revisiones fijas en `models.lock.json`; licencias openrail++, MIT y Apache-2.0. `diffusers` 0.35.2 y `accelerate` 1.10.1 | SRS §2.3 · P-23 · P-31 |
| Memoria en la GTX 1660 | Por fases: textos → embeddings de las texturas → UNet, liberando VRAM entre fases; el UNet (4.9 GB) va con **CPU offload secuencial**. Con más de 9 GB libres usa offload por modelo y con más de 14 GB todo en la GPU (RunPod) | DEC 06/11/2026 (P-22) |
| Inpainting | Una sola pasada con una **máscara de IP-Adapter por insumo** (cada región toma su textura, sin mezclarse). Se repinta la silueta de la clase destino ampliada 6 px; afuera la foto queda idéntica (composición final con la original). Resolución de la vista previa: lado largo 1024 px (múltiplos de 64); la alta resolución es del Sprint 7 | SRS §2.3 · DEC 06/11/2026 (siluetas) |
| Categoría → destino | Mantelería → mantel o mesa; sillería y mobiliario → silla o mesa; vajilla → vajilla; pista y escenario → pista o escenario; entrada → arco o entrada; exteriores → carpa. Si hay varias candidatas en la foto, el **Embedding Match** (SigLIP: textura contra el texto de cada clase) elige. Un destino por insumo; si dos insumos van al mismo, se avisa y gana el primero | SRS §2.3 paso 3 |
| Lo que no se representa | Florales e iluminación: no se pintan en la vista previa (ver P-35; la luz va con `lighting_preset`). Renta, banquete, bebidas y logística no son visibles. Cada caso sale como aviso en la respuesta | DEC 06/11/2026 (avisos claros) |
| `lighting_preset` | Se traduce a la descripción de la escena del prompt (WARM, AMBER, RGB_PARTY, NATURAL_DAY); no se recolorea la foto, para no tocar el fondo protegido | Plan Fase 2 Sprint 6 · SRS §1.1 |
| AI_RENDER_CACHE | Columnas extra: `tenant_id`, `location_photo_id`, `cache_key`, `level`, `lighting_preset`, `status`, `provider`, `warnings`, `error` y fechas. `selected_items_json` guarda la combinación, la llave, las asignaciones y la versión de modelos que devolvió el pipeline. `quotation_id` opcional (P-26) | SRS §4 · P-25, P-26 · DEC 06/11/2026 |
| Versión del pipeline en la caché | `AI_RENDER_VERSION` (variable del entorno de core-api, hoy "1") entra en la llave: se sube al cambiar modelos o parámetros del render. ai-pipeline devuelve su `models_version` en cada resultado y queda guardada | DEC 06/11/2026 (caché) |
| Cuota y espera | Se registra el consumo al encolar y **se devuelve si el render falla**. Tope por minuto `RENDERS_PER_MINUTE` = 6 (P-32). `RENDER_WAIT_SECONDS` = 6 para responder 200 o 202 (P-25) | P-25 · P-32 |
| Texturas del catálogo | `texture_sample_url` es una URL externa que escribe el salón: ai-pipeline la baja solo si apunta a internet público (sin IPs internas, sin redirecciones a la red interna, máx. 10 MB). El parche (512 px) se guarda en nuestro almacenamiento y el embedding en pgvector (`EMBED_ITEM` al guardar la textura). Si la textura cambia, el parche viejo deja de usarse | P-27 · seguridad |
| pgvector | Imagen de la base `postgis/postgis:16-3.4` + `postgresql-16-pgvector` 0.8.6 (`docker/db/Dockerfile`), desde el archivo del repositorio de PostgreSQL porque la base es Debian bullseye | P-27 |
| Texturas demo | Los insumos demo que el mockup A08 muestra con foto (Crossback, Tiffany, Mantel Terracota, Centro de mesa, Plato con filo dorado) usan esa foto como textura. El resto queda sin textura y el render lo avisa | Mockup A08 |

## Decisiones técnicas de implementación (Fase 1, ✅ aprobadas)
| Tema | Propuesta | Por qué |
|---|---|---|
| ORM y migraciones | SQLAlchemy 2 + Alembic | Pedido por MrM en el arranque del Sprint 1 |
| Autenticación | JWT (contraseña con hash bcrypt/argon2) | FastAPI no trae sesiones; JWT es el estándar |
| Endpoints no implementados del SRS §5 | Se declaran en el OpenAPI y responden 501 hasta su fase | Contrato completo desde el día 1 sin adelantar fases |
| Generación de PDF | WeasyPrint (HTML → PDF). Corre dentro del contenedor de la API (Linux, con Pango instalado en la imagen); en Windows sin GTK la prueba del PDF se omite y se corre en Docker | Reutiliza el diseño de A06 |
| Normalización de teléfonos | `phonenumbers` (port de libphonenumber de Google) | Validar E.164 de cualquier país con reglas mantenidas, no con expresiones regulares propias |
| Pruebas de interfaz | Playwright, con su propia base `salon_e2e` (DEC 05/11/2026) | Lo pide el plan desde el Sprint 2 |
