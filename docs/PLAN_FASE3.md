# Plan de la Fase 3 · Motor WhatsApp & Bot IA Conversacional Dual-Role (Sprints 9-11)

> **Estado: APROBADO por MrM el 14/11/2026**, con P-38 a P-47 y las respuestas a las preguntas abiertas (registradas en `docs/DECISIONES.md`). Sprint 9 en curso.
> Nada aquí reemplaza al SRS v5.0 ni a la Definición Operativa v1.0. Lo que no está en ellos va como **P-38 en adelante**
> (sección 12) y queda *pendiente* en `docs/DECISIONES.md` hasta que MrM lo apruebe.

**Lo que piden los documentos para esta fase**
- **SRS §6, Fase 3:** "Integración Meta Cloud API, envío de renders por WhatsApp, atención RAG de dudas de leads y soporte a invitados".
- **SRS §1.1 y §3:** un Broker de WhatsApp desacoplado del Core API, con un bot de dos modos: comercial (leads) e invitados (logística).
- **SRS §5:** `POST /api/v1/webhooks/whatsapp`, "Receptor unificado WhatsApp (Muestra renders a leads + soporte RSVP invitados)".
- **SRS §2.4, paso 4:** los renders se pueden "enviar por WhatsApp".
- **SRS §4:** las tablas `GUESTS` (first_name, phone, rsvp_status, selected_menu, table_id) e `INVITATIONS` (qr_code_hash, whatsapp_msg_id, sent_at, confirmed_at).
- **Operativo:** §2.1 (atención y calificación del lead), §2.3 (enlace de la propuesta por WhatsApp), §2.4 (invitaciones, RSVP, menú, alergias, pase QR), §2.5 (bot de dudas el día del evento), §2.6 (encuesta) y §3.3 (proceso de confirmaciones).
- **Operativo §4:** RSVP en menos de 3 clics y QR legible sin depender de internet.

**Corrección al pedido.** El pedido pone `qr_code_hash` "en GUESTS", pero el SRS §4 lo pone en **INVITATIONS**, y ya está así en el modelo (`Invitation.qr_code_hash`, único). Se respeta el SRS.

**Estado heredado**
- El render IA está en pausa: SDXL sigue como motor y P-36 y P-37 siguen sin integrar.
- El webhook del SRS §5 responde 501 desde el core-api (`routers/future.py`).
- `services/whatsapp-broker` es un esqueleto con `/health` y `/internal/jobs`, que ya aplica la capa 3 de los módulos `WHATSAPP_COMERCIAL` y `WHATSAPP_INVITADOS`.
- El límite `max_whatsapp_month` y el consumo `UsageKind.WHATSAPP_MESSAGE` ya existen (`modules.py`).
- pgvector ya está instalado (embeddings del catálogo, Sprint 6).
- Desde el Paso 0, la sesión de la web va en cookie httpOnly con CSRF y el panel `/plataforma` exige TOTP.

---

## 0. Búsqueda previa (search-first, 12/11/2026)

| Necesidad | Qué se encontró | Decisión |
|---|---|---|
| Firma del webhook | Meta firma el **cuerpo crudo** con HMAC-SHA256 y el *App Secret*, y lo manda en `X-Hub-Signature-256: sha256=…`. Se compara en tiempo constante **antes** de parsear el JSON. El GET de alta responde `hub.challenge` si `hub.verify_token` coincide. Un aviso de mayo de 2026 de typebot.io (GHSA-8vqp-r5w7-v47f) muestra el riesgo de omitir esta verificación | Se construye (unas 15 líneas) con `hmac.compare_digest`, como la firma interna que ya existe |
| Cliente de la Graph API | Las librerías de Python para la Cloud API son delgadas y poco mantenidas | `httpx`, que ya es dependencia, con la versión de la Graph API fija en la configuración |
| Precios de Meta (página oficial, leída el 12/11/2026) | Desde el 01/07/2025 se cobra **por mensaje entregado**; lo que manda el usuario no cuesta. **Desde el 01/10/2026**, los mensajes de servicio dentro de la ventana de 24 h son gratis solo hasta **1,000 por número al mes**, y las plantillas *utility* dentro de la ventana ya se cobran. *Marketing* y *authentication* siempre se cobran | El contador `max_whatsapp_month` registra cada envío. El salón paga a Meta con **su** cuenta; nosotros no contratamos nada |
| Modelo local de 6 GB | **Qwen3.5 4B** (Apache-2.0 en su tarjeta de HF, con *tool calling* y 201 idiomas; Ollama `qwen3.5:4b`, 3.3-4.0 GB) y **Qwen3.5 2B** (Apache-2.0, 2.7-3.1 GB). Phi-4-mini (MIT, unos 2.5 GB) es la alternativa | Se proponen; la latencia está en §5.1 |
| Embeddings en español | **bge-m3** (MIT, multilingüe, 1024 dimensiones; Ollama `bge-m3`) | Se propone; van en pgvector |
| QR | `segno` (BSD-3), agregado en el Paso 0 para el QR del TOTP | Se reutiliza para el pase |

---

## 1. Arquitectura (SRS §1.1: Core API, Broker y GPU desacoplados)

```
Meta Cloud API ──POST firmado──▶ whatsapp-broker  /api/v1/webhooks/whatsapp   (SRS §5)
   ▲                                │ 1. verifica X-Hub-Signature-256 (App Secret del canal del tenant)
   │                                │ 2. guarda el mensaje con UNIQUE(provider, message_id) → idempotente
   │                                │ 3. responde 200 en < 1 s y encola (Redis, ya en el stack)
   │                                ▼
   │                         worker del broker ── 5 reintentos con espera creciente → cola de fallidos
   │                                │   bot comercial / bot de invitados (secciones 3 y 4)
   │                                │   LLM (Ollama local o nube) + RAG (pgvector)
   │                                │   acciones de negocio SOLO por el core-api (mensajes firmados, como /internal hoy)
   │                                ▼
   └───── envío (proveedor) ◀── core-api: leads, disponibilidad, motor de precios, cotización, invitados, QR
```

- **El core-api sigue siendo dueño de los datos de negocio.** El broker no escribe en LEADS, QUOTATIONS ni GUESTS. Llama a endpoints internos firmados con `INTERNAL_SECRET`, el mismo patrón que ai-pipeline → core-api.
- **El broker es dueño de la conversación.** Sus tablas (P-46) van en un esquema propio `whatsapp` de la misma base.
- **El webhook se sirve desde el broker.** El proxy de producción manda `/api/v1/webhooks/whatsapp` al broker. El OpenAPI único del SRS §5 lo sigue declarando: la ruta 501 del core-api se cambia por la descripción del contrato (P-38).
- **Envíos que pide el portal.** "Enviar por WhatsApp" en A05 y A06, las invitaciones masivas y el aviso de cancelación son **trabajos firmados core-api → broker** por `/internal/jobs`. Ese endpoint ya existe y ya revisa el módulo.
- **Tenant del mensaje.** Sale del `phone_number_id` del payload, buscado en `WA_CHANNELS`. Un número desconocido responde 200, no se procesa y queda en la bitácora.

---

## 2. Proveedor de WhatsApp intercambiable (P-39, misma idea que P-22)

Una interfaz `WhatsAppProvider` con `send_text`, `send_buttons` (hasta 3), `send_list`, `send_image`, `send_document`, `send_template` y `mark_read`.

| Proveedor | Uso | Detalle |
|---|---|---|
| **SIMULADOR** | Desarrollo, demos y Playwright | Un chat dentro del portal (`/simulador-whatsapp`; sin mockup propio, se arma con los tokens de IDENTIDAD_VISUAL y las burbujas de C01-C05). Los mensajes del "teléfono" entran por **el mismo webhook**, firmados con un App Secret de desarrollo, así que corre todo el camino: firma, idempotencia, cola y bot. Las respuestas se guardan en `WA_MESSAGES` y el chat las lee. Solo existe con `WHATSAPP_SIMULATOR=1` y nunca en producción |
| **META_CLOUD** | Producción y número de prueba de Meta | Credenciales **por tenant**: `phone_number_id`, `waba_id`, token de *System User*, App Secret y verify token. Se cifran con **Fernet** (`AI_CREDENTIALS_KEY`, como RunPod en P-22) y se capturan en `/plataforma` (sección "WhatsApp" por salón). "Probar conexión" hace un GET del número en la Graph API, y no se activa sin una prueba exitosa (como `PROVIDER_NOT_TESTED`). La pista muestra solo los últimos 4 caracteres |

**Ventana de 24 h y plantillas**
- `WA_CONTACTS.last_inbound_at` dice si la ventana está abierta.
- Fuera de la ventana el proveedor **se niega** a mandar texto libre (`WINDOW_CLOSED`). Solo salen **plantillas aprobadas**.
- `WA_TEMPLATES` guarda por tenant el nombre, idioma, categoría (UTILITY o MARKETING), variables y estado (APPROVED, PENDING o REJECTED). En META_CLOUD se sincronizan desde la Graph API; en el SIMULADOR vienen de un catálogo semilla.
- Plantillas mínimas:
  - `invitacion_evento`: con botones.
  - `recordatorio_cita`
  - `cotizacion_lista`: con el enlace de la propuesta.
  - `pase_listo`
  - `encuesta_evento`
  - `aviso_cancelacion`

**Consumo**
- Cada mensaje **saliente** que acepta el proveedor suma 1 a `UsageKind.WHATSAPP_MESSAGE` del tenant.
- Al llegar a `max_whatsapp_month` se responde 429 `QUOTA_EXCEEDED` (el código que ya usa `modules.check_quota` para los renders), igual que con los renders, en las tres capas de los módulos: portal, core-api y broker.
- Los mensajes que entran no cuentan (Meta no los cobra).
- El SIMULADOR cuenta igual, para poder probar el límite.

---

## 3. Bot comercial · WHATSAPP_COMERCIAL (Op §2.1-§2.3, mockups C01 y C01b)

| Paso | Qué hace | Fuente de verdad |
|---|---|---|
| Saluda (Op §2.1) | Mensaje cálido con el nombre del salón (C01) | Tenant |
| Captura datos | Fecha tentativa, tipo de evento, aforo y presupuesto (C01: "20 de marzo 2027, unos 250, presupuesto 400 mil"). Lo extrae el LLM **con llamada a herramienta** y lo valida Pydantic (el mismo `LeadCreate`) | core-api |
| Crea o encuentra el lead | Por teléfono **E.164** (`phonenumbers`, ya en uso; aviso de duplicados del Sprint 2). Origen `WHATSAPP`, etapa `NEW` | `POST /api/v1/crm/leads` (SRS §5) por la ruta interna |
| Disponibilidad (Op §2.1) | "¿Está libre el 20/03?". Revisa EVENTS y DATE_HOLDS del recinto, los mismos datos que A04. Si está ocupada, ofrece las fechas libres más cercanas | core-api |
| Apartado de 48 h (C01b) | "Te lo aparto 48 h sin costo" crea el DATE_HOLD que ya existe (DEC Sprint 2) | core-api |
| Mueve el lead en el Kanban | Datos completos → `QUALIFIED`; cita agendada → `APPOINTMENT`; cotización enviada → `PROPOSAL_SENT` (etapas del DEC, con `NEW`, `QUALIFIED` y `WON` del SRS tal cual). Lead scoring (Op §2.1) con la regla que ya existe | core-api |
| Agenda la cita (Op §2.1) | Ofrece los horarios libres de APPOINTMENTS. Al confirmar, manda el recordatorio con `recordatorio_cita` | core-api |
| Contesta dudas (RAG) | Sobre el catálogo, las reglas del tenant (anticipo, pagos, tolerancia, cancelación, horas extra) y los recintos (nombre, dirección, aforo). **Sin paquetes comerciales** (MrM 14/11/2026): no existen en los documentos; el bot cotiza con `estimate_quote` y los insumos del catálogo | pgvector + core-api |
| Cotización y renders | Manda el PDF de la cotización (documento) y los renders adjuntos de A05 (imágenes). Activa **"Enviar por WhatsApp" en A05** (hoy deshabilitado) y en A06 | core-api → `/internal/jobs` |
| Pasa a un humano | Cuando no sabe, cuando la confianza es baja, cuando el cliente lo pide ("quiero hablar con alguien") o tras 2 malentendidos. Avisa al vendedor asignado y marca la conversación `HUMAN` | broker |

**Precios.** El bot **nunca** escribe un precio de su cabeza: toda cifra sale de la herramienta `estimate_quote`, que llama al **motor de reglas de la Fase 1** (`pricing.py`) con el aforo, la fecha y los insumos (guardarrail 2).

---

## 4. Bot de invitados · WHATSAPP_INVITADOS (Op §2.4, §2.5, §3.3; mockups C02-C05)

**Requisito.** Necesita invitados en GUESTS. Se cargan desde **B03** (lista .xlsx del anfitrión, Op §2.4), que se adelanta a esta fase (sección 8).

| Momento | Flujo | Toques |
|---|---|---|
| Invitación (C02) | Plantilla `invitacion_evento`: anfitriones, tipo de evento, fecha, recinto, fecha límite de confirmación, pases asignados, y botones **[Confirmar asistencia] [No podré asistir]** (Op §3.3 "Entrega Dinámica"). Guarda `INVITATIONS.whatsapp_msg_id` y `sent_at` | **1** |
| Menú (C02b) | Lista interactiva con los platillos del evento (Op §2.4: Carne, Pescado, Vegano, Infantil; C02b muestra los nombres del chef). Llena `GUESTS.selected_menu` | **2** (al elegir platillo sale el pase) |
| Alergias y silla de bebé (Op §2.4) | **Sin toque** (MrM 14/11/2026): con el pase va "Si tienes alguna alergia o necesitas silla para bebé, escríbelo aquí". Si responde, se guarda en `GUESTS.allergies` / `needs_high_chair` (P-44) y B01 lo refleja | — |
| Pase QR (C03) | Imagen del pase con nombre, mesa, platillo y QR, más la ubicación con mapa (Op §3.3 "mapa GPS de llegada"). `rsvp_status = CONFIRMED` e `INVITATIONS.confirmed_at` | — |
| Declina | `rsvp_status = DECLINED`; se agradece y no se manda nada más | 1 |
| Contadores (Op §3.3) | B01 actualiza al instante los platillos por tipo y los confirmados, declinados y pendientes | — |
| Dudas (C04, Op §2.5) | "¿Código de vestimenta?", "¿Dónde me estaciono?", "¿A qué hora es la recepción?", "¿En qué mesa me toca?". El RAG responde **solo** con los datos del evento y su recinto (P-44). La mesa sale de `GUESTS.table_id` | — |
| Encuesta (C05, Op §2.6) | Al día siguiente del cierre (A10), plantilla `encuesta_evento` al anfitrión y a los invitados confirmados: calificación de 1 a 5 del salón, el banquete y la atención, más un comentario | — |

**Criterio de Op §4 (RSVP en menos de 3 clics) · MrM 14/11/2026: 2 toques como máximo.** Toque 1 [Confirmar asistencia], toque 2 la lista de platillos; al elegir platillo sale el pase QR. Playwright cuenta 2 toques.

**Pase QR (P-41; Op §4: sin internet; mismo formato que el escáner de la Fase 4)**
- El contenido del QR es un **token firmado con Ed25519**: `v1.<evento>.<invitado>.<firma>`, en base64url y de unos 120 caracteres.
- El escáner de la Fase 4 descarga antes la **llave pública** y la lista de invitados del evento, así que valida la firma **sin red**. Sin la llave privada nadie puede fabricar un pase.
- `INVITATIONS.qr_code_hash` = SHA-256 del token. La base no guarda el pase completo y la puerta busca por hash.
- La llave privada es por tenant, cifrada con Fernet.

---

## 5. Modelo de lenguaje intercambiable (P-40)

| Proveedor | Qué es | Estado |
|---|---|---|
| **LOCAL** | Ollama (imagen `ollama/ollama`, MIT) en la GTX 1660. Chat: **`qwen3.5:4b`** (Apache-2.0). **`qwen3.5:2b`** (Apache-2.0) en CPU mientras el render usa la GPU. Embeddings: **`bge-m3`** (MIT, 1024 dimensiones) | Medido en §5.1 |
| **NUBE** | **Solo la interfaz**: un cliente de *chat completions* compatible con OpenAI (URL, modelo y llave cifrada con Fernet, capturados en `/plataforma`, como RunPod). No se contrata nada | Interfaz y prueba contra un servidor falso |

Elegir proveedor es un eje más en "Procesamiento IA" (P-22): activo, respaldo, "Probar" y override por tenant.

**La GPU se comparte con el render**
- El render es interactivo, en la cita de ventas (< 4 s, Op §4), y **tiene prioridad**.
- La cola de GPU del ai-pipeline gana un tipo `LLM` de prioridad baja. Mientras haya un render en curso o en cola, el bot contesta con **`qwen3.5:2b` en CPU** (`num_gpu: 0`; unos 4.5 s, §5.1): el bot nunca bloquea un render y un render nunca espera al bot.
- Con la GPU libre, el bot la usa con `keep_alive` corto (60 s) para devolver la VRAM.
- SDXL con offload ocupa casi los 6 GB, así que **no pueden estar cargados los dos a la vez**. Se valida en el Sprint 9 con una prueba de carga: un render y 5 conversaciones simultáneas.

**RAG**
- Tabla `KNOWLEDGE_CHUNKS`: tenant_id, tipo de fuente (CATALOGO, REGLAS, RECINTO, EVENTO, FAQ), source_id, texto, `embedding vector(1024)` e índice HNSW. Siempre filtrada por `tenant_id`.
- Se reindexa al cambiar la fuente: un trabajo de baja prioridad en la misma cola.
- Las reglas de negocio se pasan a frases ("El anticipo es del 30 % …") a partir de `BUSINESS_RULES`.

### 5.1 Latencia medida en esta PC

**Cómo se midió (12/11/2026)**
- `services/whatsapp-broker/scripts/medir_llm.py`, con Ollama 0.40.16 en Docker en la GTX 1660 de 6 GB, sin el render corriendo.
- Pregunta de catálogo en español, con el prompt de sistema del bot y el contexto del catálogo demo; respuesta de 50 a 80 tokens, sin *thinking*.
- Mediana de 5 corridas con el modelo ya cargado.
- Prueba de herramienta: "¿Cuánto me sale una boda de 250 personas el 20 de marzo de 2027 con sillas crossback?", con la herramienta `estimate_quote`.

| Modelo | GPU: respuesta | GPU: tokens/s | CPU (`num_gpu: 0`): respuesta | CPU: tokens/s | Herramienta |
|---|---|---|---|---|---|
| **qwen3.5:4b** | **1.7 s** | 45.9 | **8.8 s** | 9.0 | ✅ `estimate_quote(guest_count=250, event_date=2027-03-20, items=[Silla Crossback de madera])` |
| qwen3.5:2b | 1.0 s | 57.7 | 4.5 s | 11.0 | ✅ los mismos argumentos (items: "sillas crossback") |
| bge-m3 (embeddings) | 0.06-0.08 s para 2 textos ya cargado; 16 s la primera vez, cuando carga el modelo | | | | 1024 dimensiones ✅ |

**Lectura**
- En GPU el 4B contesta en menos de 2 s, de sobra para WhatsApp.
- En CPU (mientras hay un render) tarda unos 9 s; el 2B baja a unos 4.5 s.
- Propuesta: el **4B en GPU** y el **2B en CPU** cuando la GPU está ocupada, en lugar del 4B en CPU.
- Los dos eligieron bien la herramienta y sus argumentos en español: no inventaron precio.
- Cambiar entre GPU y CPU recarga el modelo, unos 10-20 s: así salen los 21.5 s de la prueba de herramienta, que vino justo después de las corridas en CPU. Por eso la política del Sprint 9 decide **por conversación**, no por mensaje, y deja calientes los dos modelos (4B en VRAM y 2B en RAM) cuando la memoria alcanza.
- **No se midió todavía con el render corriendo al mismo tiempo**: la CPU también la usa SDXL con offload. Es un criterio del Sprint 9.
- **Prueba de carga del Sprint 9 (14/11/2026):** con un render real en curso, 1 conversación en CPU (2B) da 6.3 s; 5 simultáneas dan una mediana de 22.6 s (p95 28.8 s), sin errores. La RAM no alcanza para tener calientes el 4B y el 2B durante un render: solo el 2B en CPU (AVANCE).
- La PC tiene unos 0.5 GB de RAM libres con Docker. Ollama se apagó al terminar la medición (`docker rm -f ollama-medicion`); los modelos quedan en el volumen `ollama-models`.

---

## 6. Guardarrailes del bot

1. **Solo datos del tenant.** El `tenant_id` sale del canal, nunca del mensaje. El RAG filtra por tenant. Sin un fragmento con similitud suficiente contesta "no tengo ese dato" y ofrece pasarlo con una persona.
2. **Nunca inventa precios.** Las cifras solo salen de `estimate_quote`, que usa el motor de la Fase 1. Una **revisión posterior** busca toda cantidad de dinero de la respuesta en los resultados de las herramientas del turno; si una no está, la respuesta se cambia por la transferencia a un humano.
3. **No promete disponibilidad ni apartados** sin la respuesta de la herramienta.
4. **Registra cada conversación.** `WA_MESSAGES` guarda entradas y salidas. `BOT_TURNS` guarda el prompt, las herramientas, los resultados, la latencia y el modelo. Se ve en A03, en la pestaña "Conversación".
5. **El vendedor puede tomar el control.** El botón **"Tomar conversación"** en A03 la pone en `HUMAN`: el bot se calla y el vendedor escribe desde el portal (texto dentro de la ventana de 24 h, plantilla fuera de ella). "Devolver al bot" la regresa.
6. **Inyección de prompts.** El texto del cliente nunca es instrucción. Las herramientas solo hacen lo que su esquema permite: no hay herramienta para borrar, cambiar precios ni leer otros leads.
7. **Privacidad.** No se registran tokens ni secretos. Los teléfonos se enmascaran en los logs técnicos y solo aparecen completos en la ficha del lead.

---

## 7. Cancelación de un evento confirmado (extensión P-42)

- **De dónde sale.** Op §3.1 define la grilla (> 90 días: 80 %; 30-90 días: 50 %; < 30 días: 0 %), ya configurable en `BUSINESS_RULES.cancellation_policy_json`. `pricing.refund_percentage` ya calcula el porcentaje. **Ningún sprint del SRS §6 tiene el flujo**, por eso es extensión.
- **Endpoint.** `POST /api/v1/events/{id}/cancel`, solo ADMIN, con motivo:
  - Días de anticipación en la zona horaria del salón.
  - Reembolso = pagos recibidos × porcentaje. Se registra como `PAYMENTS.kind = REFUND`, que el ejecutivo marca cuando lo hace (como P-16, sin pasarela).
  - `EVENTS.status = CANCELLED` (columna nueva).
  - La fecha se libera: el único (recinto, fecha) pasa a índice parcial `WHERE status <> 'CANCELLED'`.
  - El lead se queda en WON, con nota en su bitácora.
  - Aviso al anfitrión con la plantilla `aviso_cancelacion`, con monto y porcentaje.
  - Aviso opcional a los invitados con invitación enviada.
- **Pantalla.** Sin mockup propio: va en A10, como acción "Cancelar evento" con un diálogo que muestra el cálculo antes de confirmar.

---

## 8. Pantallas pendientes: a qué fase van

| Pantalla | Fase | Por qué |
|---|---|---|
| **A04 Calendario** | **3** (Sprint 9) | El bot consulta la misma disponibilidad (Op §2.1). Muestra eventos, apartados y citas por recinto (Op §1.1 "Calendario de Reservas") |
| **A10 Cierre de evento** | **3** (Sprint 11) | Detona la encuesta (Op §2.6) y aloja la cancelación (P-42). La conciliación de horas extra y consumos usa las reglas que ya existen |
| **B01 Panel del anfitrión** | **3** (Sprint 11) | Monitor de RSVP y contadores de platillos (Op §3.3) |
| **B03 Lista de invitados** | **3** (Sprint 11) | Sin invitados no hay invitaciones. Importa el .xlsx (Op §2.4) con nombre, teléfono, grupo y mesa |
| **B04 Propuesta y pago** | **3** (Sprint 10) | El cliente recibe el enlace por WhatsApp y acepta en línea (Op §2.3). Aceptación en línea + apartado de 48 h (DATE_HOLD). El anticipo lo registra el ejecutivo (P-16): ahí el lead pasa a WON y se crea el HOST (P-43). Interfaz `PaymentProvider` con MANUAL activo y espacio para una pasarela futura (Mercado Pago / Stripe con la cuenta del salón), sin integrarla (MrM 14/11/2026) |
| B02 Croquis de mesas | 4 | SRS §6 Fase 4 (Konva.js) |
| C01-C05 | 3 | Son los flujos de las secciones 3 y 4 |
| D01-D03 Escáner, resultado y llegadas | 4 | SRS §6 Fase 4 ("escáner QR en app móvil") |

**Acceso del anfitrión (B01, B03, B04).** El rol HOST ya existe. Al pasar a WON se crea su usuario y se le manda por WhatsApp un enlace de un solo uso para definir su contraseña (P-43).

---

## 9. Pruebas sin pagar

- **Desarrollo y CI:** el SIMULADOR, sin cuentas ni internet. Playwright recorre C01-C05 en el chat simulado.
- **Contra Meta real:** el **número de prueba** que Meta da gratis en la app de desarrollador (hasta 5 destinatarios verificados) y un **túnel gratis** al webhook (Cloudflare *quick tunnel*, sin cuenta).
- Paso a paso en `docs/GUIA_WHATSAPP.md`. **No se crean cuentas: las crea MrM.**

---

## 10. Sprints y criterios de aceptación

### Sprint 9 · Broker, proveedor intercambiable, simulador, LLM y RAG, A04
- **Broker**
  - GET y POST `/api/v1/webhooks/whatsapp`, con firma sobre el cuerpo crudo.
  - Idempotencia por `message_id`.
  - Cola Redis con 5 reintentos con espera creciente y cola de fallidos.
  - Estados de entrega (sent, delivered, read, failed).
- **Proveedor:** SIMULADOR y META_CLOUD. Credenciales por tenant en `/plataforma`, con "Probar". Ventana de 24 h, plantillas y consumo.
- **LLM:** LOCAL (Ollama) y NUBE (solo la interfaz); prioridad de la GPU; `KNOWLEDGE_CHUNKS` con bge-m3 e indexación del catálogo, las reglas y los recintos.
- **Pantallas:** A04 Calendario y el chat del simulador.
- **Aceptación**
  - [ ] Un POST sin firma o con firma mala da 401 y no deja rastro en la base. El mismo `message_id` dos veces se procesa una sola vez.
  - [ ] Si el bot falla 5 veces, el mensaje queda en la cola de fallidos, visible en `/plataforma`.
  - [ ] Fuera de la ventana de 24 h, el texto libre se rechaza con `WINDOW_CLOSED` y la plantilla sí sale.
  - [ ] En el límite mensual: 429 `QUOTA_EXCEEDED` en las 3 capas.
  - [ ] Las credenciales de Meta no aparecen completas en ninguna respuesta ni log (prueba que las busca).
  - [ ] Con un render en curso, el bot contesta en CPU sin frenar el render. Latencias en GPU y en CPU anotadas en AVANCE.
  - [ ] RAG: un tenant nunca recupera fragmentos de otro (prueba con 2 tenants).

### Sprint 10 · Bot comercial (C01, C01b), envío de renders y cotización, B04, tomar el control
- Herramientas del bot sobre rutas internas del core-api: `find_or_create_lead`, `check_availability`, `hold_date`, `book_appointment`, `estimate_quote`, `send_quotation` y `handoff`.
- "Enviar por WhatsApp" activo en A05 y A06.
- B04 con enlace firmado y aceptación en línea.
- Pestaña "Conversación" en A03, con "Tomar conversación" y "Devolver al bot".
- **Aceptación**
  - [ ] En el simulador, el guion de C01 y C01b (boda de 250 personas el 20/03/2027 con presupuesto de 400 mil) termina con el lead en la etapa correcta del Kanban y un apartado de 48 h.
  - [ ] Ninguna cifra de una respuesta deja de cuadrar con el motor (30 preguntas de precio; el post-chequeo atrapa una cifra inventada a propósito).
  - [ ] Una pregunta fuera de los datos del tenant da "no tengo ese dato" y ofrece a una persona; nunca da un dato de otro salón.
  - [ ] Con la conversación en HUMAN el bot no responde; el vendedor escribe desde A03 y el mensaje llega al simulador.
  - [ ] Desde A05, el render llega como imagen y el PDF como documento, y cada uno cuenta 1 en el consumo.

### Sprint 11 · Bot de invitados (C02-C05), B03, B01, A10 y cancelación
- B03: importación .xlsx con validación por fila de teléfono E.164 y duplicados.
- Invitaciones masivas con plantilla, respetando el límite del plan.
- RSVP en 2 toques (alergias y silla de bebé por texto, sin toque).
- Pase QR Ed25519 (P-41).
- B01 con contadores en vivo.
- Bot de dudas con los datos logísticos (P-44).
- A10 con cierre, encuesta y cancelación (P-42).
- **Aceptación**
  - [ ] RSVP completo en 2 toques en el simulador (Playwright cuenta los clics).
  - [ ] El pase se valida con solo la llave pública y sin red (prueba unitaria). Uno alterado o de otro evento se rechaza.
  - [ ] B01 cambia los contadores al confirmar un invitado, sin recargar.
  - [ ] "¿En qué mesa me toca?" responde la mesa de `GUESTS.table_id`; sin mesa, responde "aún no tienes mesa asignada".
  - [ ] Cancelar a 100, 60 y 10 días da 80 %, 50 % y 0 % sobre lo pagado, libera la fecha y avisa al anfitrión.
  - [ ] La encuesta sale al día siguiente del cierre y sus respuestas se ven en A10.

**Siempre:** pruebas de core-api, broker, ai-pipeline y Playwright en verde; security-review del broker antes de cerrar el Sprint 9 (firma, idempotencia, inyección de prompts); commits con la referencia al documento.

---

## 11. Riesgos

| Riesgo | Prob. | Mitigación |
|---|---|---|
| La GPU de 6 GB no aguanta el render y el LLM a la vez | Alta | Prioridad del render y el bot en CPU mientras tanto (§5), validado en el Sprint 9. Si la CPU es lenta: el modelo de 2B o la NUBE |
| Un modelo de 4B se equivoca al llamar herramientas en español | Media | Esquemas cortos, una herramienta por intención, validación Pydantic y reintento con el error. Suite de 50 frases de C01-C05 como regresión |
| Meta cobra el servicio por encima de 1,000 al mes y las plantillas *utility* desde el 01/10/2026 | Segura | Contador por tenant con el límite del plan; la guía explica los costos; el salón paga con su cuenta |
| Aprobación lenta de plantillas | Media | El SIMULADOR permite avanzar; las plantillas se mandan a aprobación al inicio del Sprint 9 |
| Sprint 11 cargado (6 frentes) | Alta | Si no cierra, A10 (cierre y encuesta) y la cancelación pasan a un Sprint 11b; RSVP, QR y dudas van primero |
| RAM de la PC de desarrollo (≈ 0.5 GB libres con Docker) | Alta | Ollama solo al probar el bot; `keep_alive` corto |
| Teléfonos de invitados (datos personales) | Media | Solo los ve el tenant; logs enmascarados; borrado 90 días después del evento (P-45) |

---

## 12. Extensiones propuestas (pendientes de MrM; registradas en `DECISIONES.md`)

| ID | Propuesta | Por qué no contradice los documentos |
|---|---|---|
| **P-38** | El webhook del SRS §5 lo sirve **whatsapp-broker** (el proxy manda la ruta ahí); el core-api solo lo declara en el OpenAPI único | SRS §1.1 separa el Broker; la ruta y el contrato del §5 no cambian |
| **P-39** | Proveedor de WhatsApp intercambiable SIMULADOR / META_CLOUD, con credenciales por tenant cifradas, ventana de 24 h, plantillas y consumo contra `max_whatsapp_month` | SRS §6 pide la Meta Cloud API; el simulador solo sirve para probar |
| **P-40** | LLM intercambiable LOCAL (Ollama `qwen3.5:4b` en GPU, 1.7 s; `qwen3.5:2b` en CPU con la GPU ocupada, 4.5 s) / NUBE (solo la interfaz); embeddings `bge-m3` en pgvector; prioridad del render en la GPU | SRS §3 y §6 piden RAG y no fijan el modelo |
| **P-41** | Pase QR = token Ed25519; `INVITATIONS.qr_code_hash` = SHA-256 del token; llave pública por tenant para validar sin internet | SRS §4 `qr_code_hash`; Op §4 QR sin internet |
| **P-42** | Cancelación de un evento confirmado: `EVENTS.status`, `PAYMENTS.kind = REFUND` y aviso por WhatsApp | Op §3.1 define la grilla; ningún sprint la tenía |
| **P-43** | Usuario HOST creado al pasar a WON, con enlace de un solo uso por WhatsApp | Op §2.3 "se desbloquea el Panel de Planeación para el Anfitrión" |
| **P-44** | Datos logísticos del evento (`EVENT_DETAILS`): anfitriones, hora de recepción, código de vestimenta, estacionamiento, dirección y mapa, platillos, fecha límite de RSVP. `GUESTS` gana `allergies`, `needs_high_chair` y `group_name`; `EVENT_TABLES` mínima (número y nombre), que la Fase 4 completa con geometría | Op §2.4, §2.5 y §3.3 los piden; el SRS §4 no tiene dónde guardarlos. `table_id` sigue en GUESTS |
| **P-45** | Retención: teléfonos y conversaciones de invitados se borran 90 días después del evento | Privacidad; no hay regla en los documentos |
| **P-46** | Tablas nuevas en el esquema `whatsapp` (`WA_CHANNELS`, `WA_CONTACTS`, `WA_MESSAGES`, `WA_TEMPLATES`, `BOT_TURNS`), más `KNOWLEDGE_CHUNKS` y `SURVEY_RESPONSES` | Son nuevas; no tocan las del SRS §4 |
| **P-47** | `GUESTS.rsvp_status` = PENDING / CONFIRMED / DECLINED | El modelo dejó los valores "para la Fase 3" |

**Respuestas de MrM (14/11/2026, en DECISIONES)**
1. RSVP: 2 toques como máximo (Confirmar y platillo); alergias y silla de bebé por texto, sin toque.
2. Paquetes: no existen en los documentos; el bot no los ofrece.
3. B04: aceptación en línea + apartado de 48 h; anticipo registrado por el ejecutivo (P-16) → WON + HOST (P-43); `PaymentProvider` con MANUAL activo. La pasarela queda pendiente antes de producción.
4. Encuesta: al anfitrión y a los invitados confirmados.

**Ajustes de MrM al Sprint 9 (14/11/2026)**
- `WHATSAPP_SIMULATOR=1` con entorno de producción impide que el broker arranque (con prueba).
- Prueba de carga: si la RAM no alcanza para dejar calientes el 4B (GPU) y el 2B (CPU), solo el 2B en CPU mientras hay render; se anota en AVANCE.
