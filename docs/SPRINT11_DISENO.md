# Diseño del Sprint 11 · Invitados, RSVP, pase QR, datos del evento y cancelación

> **Estado: DISEÑO para revisión de MrM (21/11/2026). Todavía no hay código.**
> **Actualizado el 21/11/2026** con las decisiones de MrM sobre Q4, Q5, Q6 y Q7 (`docs/DECISIONES.md`, "Decisiones de MrM para el Sprint 11"). El cambio grande es **Q5: una fila de GUESTS cubre N personas**, con un solo pase QR y un platillo por persona. Cambian las secciones 3, 4, 5, 6, 7 y 8, y la 9 suma preguntas nuevas.
> Base: SRS v5.0 (§3, §4, §5, §6 Fase 3), Definición Operativa v1.0 (§2.4, §2.5, §2.6, §3.1, §3.3, §4),
> `docs/PLAN_FASE3.md` (§4, §7, §10 Sprint 11, §11) y `docs/DECISIONES.md` (P-41, P-42, P-44, P-47 y las decisiones del 14/11/2026).
> Todo lo que los documentos no dicen está en la **sección 9 como pendiente**. El modelo y los diagramas están en `docs/sprint11/`.

**Objetivo.** Dejar fijos los tipos, los módulos, los endpoints y las migraciones de P-47 (estados del invitado), P-41 (pase QR Ed25519), P-44 (EVENT_DETAILS y GUESTS) y P-42 (cancelación) antes de escribir código. El flujo del invitado y el del evento se revisaron con un modelo de estados contra 7 reglas.

---

## 1. Alcance: Sprint 11 y Sprint 11b

El plan marca el Sprint 11 como cargado: tiene 6 frentes y un riesgo "Alta" (PLAN_FASE3 §11). Por eso este diseño ya lo parte como dice el plan: **RSVP, QR y dudas van primero**, y A10 y la cancelación pasan al Sprint 11b.

| Sprint | Qué entra | Migración |
|---|---|---|
| **11** | B03 (importar .xlsx), invitaciones masivas, RSVP en 2 toques, pase QR Ed25519 (P-41), B01 con contadores, bot de dudas con los datos del evento (P-44), datos del evento (EVENT_DETAILS) y mesas mínimas (EVENT_TABLES) | `0025` |
| **11b** | A10: cierre del evento y encuesta (Op §2.6), y cancelación con reembolso (P-42) | `0026` |

El Sprint 11 ya deja puesta la única guarda que la cancelación necesita (sección 4, `guest_flow.accepts_guest_messages`). Así el 11b solo cambia su condición y no toca los envíos.

---

## 2. Dos formas que se compararon (skill architect)

| | **A · Conversación con estado** | **B · Botones con identidad (elegida)** |
|---|---|---|
| Idea | El broker recuerda en qué paso va cada invitado ("esperando platillo") | Cada botón lleva su propio dato: `rsvp:si:<invitation_id>`, `rsvp:no:<invitation_id>`, `rsvp:plato:<invitation_id>:<código>`. El broker solo reenvía el toque al core-api |
| Dueño del estado | Dos dueños: el broker (el paso) y el core-api (GUESTS) | **Uno:** el core-api, en GUESTS e INVITATIONS |
| Valores de `rsvp_status` | Pide un valor intermedio ("eligiendo platillo") que P-47 no tiene | Solo PENDING, CONFIRMED y DECLINED (P-47, tal cual) |
| Botones viejos | Un toque viejo choca con el paso guardado | Cada toque se evalúa contra el estado actual con una sola función. Es idempotente: tocar dos veces da lo mismo |
| Lo que el broker sabe | El flujo del RSVP | Nada del RSVP: enruta y envía |

Se elige **B**. Cada pieza de estado tiene un solo dueño y cada toque tiene una sola ruta. El broker no necesita saber del RSVP.

---

## 3. Tipos (forma de los datos)

Bosquejos en Python. Los nombres de tablas y columnas del SRS §4 van tal cual.

```python
# core-api/app/models.py
class RsvpStatus(str, enum.Enum):        # P-47 · SRS §4 GUESTS.rsvp_status
    PENDING = "PENDING"; CONFIRMED = "CONFIRMED"; DECLINED = "DECLINED"

class EventStatus(str, enum.Enum):       # P-42 (CANCELLED) · Op §2.6 (CLOSED) · Sprint 11b · ver pendiente Q1
    CONFIRMED = "CONFIRMED"              # SRS §4 EVENTS: "Evento confirmado"
    CLOSED = "CLOSED"; CANCELLED = "CANCELLED"

class PaymentKind(...):  REFUND = "REFUND"   # P-42 · Sprint 11b (se suma a DEPOSIT/SECOND/FINAL)

# core-api/app/schemas.py
class MenuOption(BaseModel):             # P-44 · Op §2.4 / §3.3
    code: constr(pattern=r"^[A-Z0-9_]{1,20}$")   # lo que se guarda en GUESTS.selected_menu
    name: constr(min_length=1, max_length=60)    # "Medallón de Res al Oporto"
    button: constr(min_length=1, max_length=20)  # título del botón de WhatsApp (límite de Meta); ver Q4
    description: constr(max_length=72) | None = None

class EventDetails(BaseModel):           # P-44 · EVENT_DETAILS
    host_names: constr(min_length=1, max_length=200)
    reception_time: time | None
    dress_code: str | None
    parking: str | None
    menu_options: conlist(MenuOption, min_length=1, max_length=10)  # ver Q4
    rsvp_deadline: date | None

class GuestImportRow(BaseModel):         # B03 · Op §2.4: nombre, teléfono, grupo y mesa · Q5: pases
    first_name: constr(min_length=1, max_length=200)   # SRS §4; en un grupo es el nombre de la fila ("Familia López")
    phone: E164Phone                      # phones.py (phonenumbers), México por defecto
    group_name: constr(max_length=120) | None
    table_number: conint(ge=1) | None
    party_size: conint(ge=1, le=20) = 1   # Q5 · "pases" en el .xlsx; vacío = 1 · tope por confirmar (Q18)

class ImportError_(BaseModel): row: int; field: str; code: Literal["REQUIRED", "BAD_PHONE", "DUPLICATE_IN_FILE", "DUPLICATE_IN_EVENT", "BAD_TABLE", "BAD_PARTY_SIZE"]

# Q5 · reparto de platillos de una fila: {código: personas}. Con CONFIRMED suma party_size; si no, está vacío
MenuCounts = dict[MenuCode, PositiveInt]

# Toques del invitado: una unión cerrada, parseada en la frontera (broker → core-api)
RsvpTap = (Confirm(invitation_id) | Decline(invitation_id)
           | PickDish(invitation_id, code)        # toque 2: el platillo de TODA la fila → menu_counts = {code: N}
           | MovePerson(invitation_id, code))     # opcional, después del pase: una persona pasa al platillo `code`

@dataclass(frozen=True)
class RsvpOutcome:                       # lo que decide guest_flow.apply_tap; el broker solo lo envía
    kind: Literal["SHOW_DISHES", "PASS", "RESEND_PASS", "DISH_MOVED", "DECLINED", "REFUSED"]
    reason: Literal["EVENT_NOT_OPEN", "ALREADY_ANSWERED", "UNKNOWN_DISH", "NOBODY_LEFT_TO_MOVE"] | None
    messages: list[OutboundMessage]      # textos, botones, imagen del pase, ubicación

# core-api/app/passes.py
@dataclass(frozen=True)
class PassToken:                         # P-41: "v1.<evento>.<invitado>.<firma>" en base64url
    event_id: UUID; guest_id: UUID; signature: bytes   # firma Ed25519 de "v1.<evento>.<invitado>"

class InvalidPass(Exception): reason: Literal["FORMAT", "SIGNATURE", "OTHER_EVENT"]

@dataclass(frozen=True)
class CancellationQuote:                 # P-42 · Sprint 11b · lo que A10 muestra antes de confirmar
    days_before: int                     # en la zona del salón (clock.tenant_today)
    refund_percentage: Decimal           # pricing.refund_percentage(cancellation_policy_json, days_before)
    paid_total: Decimal                  # DEPOSIT + SECOND + FINAL, sin REFUND
    refund_amount: Decimal               # money(paid_total × %)
```

**N personas, un platillo cada una, en 2 toques (Q5).**
- **Toque 2** elige el platillo de **toda la fila**: `menu_counts = {código: N}`, y con ese toque sale el pase. `GUESTS.selected_menu` (SRS §4) guarda ese código, el "platillo del grupo".
- **Si N > 1**, con el pase sale un mensaje opcional: "Pedimos *Res* para los 4. Si alguien quiere otro platillo, toca el suyo, una vez por persona". Lleva botones con los **otros** platillos: con 4 platillos son 3 botones, que caben en un mensaje.
  - Cada toque es un `MovePerson`: pasa a **una** persona del platillo del grupo al platillo tocado, y responde "Anotado: 3 Res, 1 Vegano".
  - Cuando el platillo del grupo ya no tiene a nadie, responde `NOBODY_LEFT_TO_MOVE`.
  - Tocar de nuevo el platillo del grupo en el mensaje anterior es un `PickDish`: vuelve a dejar a los N en ese platillo, así que sirve para empezar de nuevo.
- Estos toques son **opcionales**: el pase ya llegó en el toque 2, así que la regla de 2 toques se cumple. El anfitrión también puede corregir el reparto en B03.
- **Por qué así:** es determinista, igual que los botones de RSVP, y no hay que interpretar texto libre. La alternativa era "escríbenos '2 res y 2 vegano'", que pide entender el texto con el riesgo de Q8.

**Tamaño del token (inferido, no medido).** 2 + 1 + 22 + 1 + 22 + 1 + 86 = **135 caracteres**: dos UUID de 16 bytes y una firma de 64 bytes, en base64url sin relleno. El plan decía "unos 120". El QR sigue siendo pequeño (versión 7 u 8 con corrección M).

---

## 4. Módulos y quién es dueño de qué

| Módulo | Servicio | Dueño de | Puro |
|---|---|---|---|
| `app/guest_flow.py` | core-api | La **única** función de transición de la fila: `apply_tap(guest, invitation, event, details, tap, today) -> RsvpOutcome` y `accepts_guest_messages(event) -> bool`. Es el diagrama de la sección 8 escrito como tabla. Con Q5 también es dueña de `menu_counts`: PickDish lo llena con N, MovePerson mueve a una persona y Decline lo vacía. Nadie más lo escribe, salvo el PATCH de B03 (sección 6), que lo valida con la misma regla `sum(menu_counts) == party_size` | Sí |
| `app/passes.py` | core-api | `sign(private_key, event_id, guest_id) -> str`, `verify(public_key, token, event_id) -> UUID` (lanza `InvalidPass`), `qr_hash(token) -> str` (SHA-256 en hex), `ensure_tenant_keys(db, tenant)` y la imagen del pase (Pillow + `segno`, ya instalados) | Casi todo |
| `app/guest_import.py` | core-api | Leer el .xlsx (`openpyxl`, MIT, **dependencia nueva**) y validar cada fila → `list[GuestImportRow] | list[ImportError_]` | Sí |
| `app/routers/events.py` | core-api | Rutas del portal: eventos, datos del evento, invitados, envío de invitaciones, resumen de RSVP; en 11b, cancelar y cerrar | No |
| `app/routers/guest_tools.py` | core-api | Rutas internas firmadas para el broker (RSVP, notas, contexto, entrega) | No |
| `app/event_lifecycle.py` | core-api · 11b | `quote_cancellation`, `cancel(event, reason, notify_guests, by)` y `close(...)`, con candado `FOR UPDATE` sobre el evento | La cotización sí |
| `app/routers/whatsapp.py` (`authorize-send`) | core-api | La **puerta** de todo envío. Para `kind = GUESTS` también revisa el evento y el invitado bajo candado (sección 8.3) | No |
| `app/guests_bot.py` | broker | Enrutar lo que entra en modo WHATSAPP_INVITADOS: los toques `rsvp:*` van al core-api; el texto libre va a las dudas (RAG) o a las notas de alergias (Q8) | No |
| `app/outbound.py` (+ `SEND_GUEST_INVITATIONS`) | broker | Envío masivo con la plantilla `invitacion_evento`, uno por uno, cada uno por `providers.send` (ventana de 24 h, plantilla aprobada, `authorize-send`) | No |
| `app/rag.py` | broker | Filtro nuevo por evento (sección 6.4) | No |

Reglas de frontera:
- El broker no escribe en GUESTS ni en INVITATIONS (PLAN_FASE3 §1). Solo llama a rutas internas firmadas con `INTERNAL_SECRET`.
- `apply_tap` no hace I/O. El router toma los candados, llama a `apply_tap`, guarda el resultado y lo devuelve al broker.
- El HOST ve solo sus eventos. Se resuelve con `host_invites` (`user_id`, `lead_id`) → `quotations.lead_id` → `events`, en una sola función `events_visible_to(user)`, **sin columna nueva**.

---

## 5. Modelo de datos y migraciones

Los atributos del SRS §4 se conservan tal cual. Todo lo demás es extensión aprobada (P-41, P-42, P-44, P-47) o queda pendiente.

### 5.1 `0025_sprint11_invitados_rsvp_pase` (Sprint 11)

| Tabla | Cambio | Fuente |
|---|---|---|
| `guests` | `rsvp_status`: de `String(30)` a enum `rsvp_status` (PENDING/CONFIRMED/DECLINED), `NOT NULL DEFAULT 'PENDING'`; los NULL que haya pasan a PENDING | P-47 · SRS §4 |
| `guests` | `allergies Text NULL`, `needs_high_chair Boolean NOT NULL DEFAULT false`, `group_name String(120) NULL` | P-44 · Op §2.4 |
| `guests` | `party_size Integer NOT NULL DEFAULT 1 CHECK (party_size BETWEEN 1 AND 20)`: personas que cubre la fila | **Q5** (MrM 21/11/2026) |
| `guests` | `menu_counts JSONB NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(menu_counts) = 'object')`: `{código: personas}`. Con CONFIRMED suma `party_size`; con PENDING o DECLINED está vacío. Lo escriben solo `apply_tap` y el PATCH de B03. `selected_menu` (SRS §4) guarda el platillo del grupo, el del toque 2 | **Q5** · SRS §4 `selected_menu` |
| `guests` | `phone` se guarda en E.164. Índice único parcial `uq_guests_event_phone (event_id, phone) WHERE phone IS NOT NULL` | Plan Sprint 11 ("duplicados"); el bot encuentra al invitado por su número |
| `guests` | `table_id` pasa a FK compuesta `(event_id, table_id) → event_tables(event_id, id)`, `ON DELETE SET NULL (table_id)`: la base no deja poner a un invitado en una mesa de otro evento | P-44 · SRS §4 `table_id` |
| `event_tables` *(nueva)* | `id`, `event_id` FK, `number Integer`, `name String(60) NULL`, `UNIQUE(event_id, number)`, `UNIQUE(event_id, id)`. La Fase 4 le agrega la geometría | P-44 |
| `event_details` *(nueva)* | `event_id` PK/FK, `host_names`, `reception_time Time`, `dress_code Text`, `parking Text`, `menu_options JSONB` (lista de `MenuOption`), `rsvp_deadline Date`, `updated_at`. La dirección y el mapa **no se copian**: salen de `locations.address` y `locations.geo_coordinates` (SRS §4, PostGIS) | P-44 |
| `invitations` | `qr_code_hash` pasa a **NULL** hasta que el invitado confirma (sigue `UNIQUE`). `UNIQUE(guest_id)`: una invitación por invitado | SRS §4 · P-41 · regla 2 |
| `tenants` | `pass_private_key_enc Text NULL` (Ed25519 cifrada con Fernet, como las credenciales de WhatsApp) y `pass_public_key Text NULL` (32 bytes en base64url). Se crean la primera vez que se usan, con `FOR UPDATE` sobre el tenant | P-41 |

### 5.2 `0026_sprint11b_cierre_y_cancelacion` (Sprint 11b)

| Tabla | Cambio | Fuente |
|---|---|---|
| `events` | `status` enum `event_status` `NOT NULL DEFAULT 'CONFIRMED'`; `cancelled_at`, `cancelled_by` FK users, `cancel_reason Text`, `refund_percentage Numeric(5,2)`, `refund_amount Money`; `closed_at`, `closed_by`, `closure_json JSONB` | P-42 · Op §2.6 |
| `events` | Se cambia `uq_events_location_date` por el índice único parcial `uq_events_location_date_active (location_id, event_date) WHERE status <> 'CANCELLED'`: cancelar libera la fecha | P-42 |
| `payment_kind` | `ADD VALUE 'REFUND'` | P-42 |
| `survey_responses` *(nueva)* | `id`, `tenant_id`, `event_id`, `guest_id NULL` (NULL = el anfitrión), `salon`, `banquet`, `service` (1 a 5, `CHECK`), `comment Text`, `created_at`; `UNIQUE(event_id, guest_id)` | P-46 · Op §2.6 · PLAN §4 C05 |

**A qué más le pega el 11b (blast radius, leído en el código):**
- Disponibilidad, que debe ignorar los eventos CANCELLED: `app/agenda.py:36` y `app/routers/bot_tools.py:120`.
- Sumas de pagos, que deben dejar fuera REFUND: `routers/calendar.py:46`, `routers/dashboard.py:95` y `:98`, y `routers/quotations.py:88` y `:348`. Por ejemplo, el tope "lo pagado no pasa del total" no debe contar un reembolso como pago.
- Calendario A04 (`calendar.py:44`) y "Eventos del mes" de A01 (`dashboard.py:92`, `:101`): ¿muestran los cancelados? Es la pendiente Q12.

---

## 6. Endpoints

### 6.1 Portal (`/api/v1`, sesión con CSRF; módulo WHATSAPP_INVITADOS donde hay envío)

| Método y ruta | Quién | Qué | Sprint |
|---|---|---|---|
| `GET /events` | ADMIN, SALES (todo el tenant) y HOST (los suyos) | Lista de eventos con su estado | 11 |
| `GET /events/{id}/details` · `PUT /events/{id}/details` | ADMIN, SALES, HOST (el suyo) | EVENT_DETAILS (P-44). Valida `menu_options` (1 a 10, códigos únicos) | 11 |
| `POST /events/{id}/guests/import` | ADMIN, SALES, HOST | .xlsx de B03 con las columnas nombre, teléfono, grupo, mesa y **pases** (Q5; vacío = 1). **Todo o nada** (Q6, decidido): con cualquier fila mala responde 422 con `errors[]` por fila, no guarda nada, y B03 muestra los errores. Crea las mesas que falten por número | 11 |
| `GET /events/{id}/guests?status=&group=` | ADMIN, SALES, HOST | Tabla de B03: estado, pases, reparto de platillos, grupo, mesa, alergias y silla para bebé | 11 |
| `PATCH /events/{id}/guests/{guest_id}` | ADMIN, SALES, HOST | Corregir grupo, mesa, alergias, silla para bebé, **pases** y **reparto de platillos**. Si la fila está CONFIRMED y cambian los pases, el mismo PATCH trae el `menu_counts` nuevo y debe sumar los pases nuevos; si no, responde 422 `MENU_COUNTS_MISMATCH`. B03 lo prellena: quita del platillo que no es el del grupo y agrega al del grupo. Los pases no cambian después de que alguien de la fila entró. **No** cambia `rsvp_status`: eso solo lo hace el invitado | 11 |
| `POST /events/{id}/invitations/send` | ADMIN, SALES, HOST | "Enviar invitaciones por WhatsApp" (B03). Crea las INVITATIONS que falten y encola **un** trabajo `SEND_GUEST_INVITATIONS`. 409 `EVENT_DETAILS_INCOMPLETE` sin anfitriones o sin platillos; 409 `EVENT_NOT_OPEN` si no está CONFIRMED. Si el lote no cabe en el cupo, **se rechaza completo** (Q7, decidido): 429 `QUOTA_EXCEEDED` con `{requested, remaining, missing}`, y la pantalla dice cuántas invitaciones faltan para el cupo. El lote cuenta **filas**, una plantilla por fila, no personas. Responde 202 | 11 |
| `GET /events/{id}/rsvp-summary` | ADMIN, SALES, HOST | B01 cuenta **personas** (sección 6.5). Lo consulta cada 5 s (abajo) | 11 |
| `GET /events/{id}/cancellation` | ADMIN | Vista previa de `CancellationQuote` para el diálogo de A10 | 11b |
| `POST /events/{id}/cancel` | ADMIN | `{reason, notify_guests}` → sección 7. 409 si no está CONFIRMED | 11b |
| `POST /events/{id}/close` | ADMIN, SALES | Cierre y conciliación (Op §2.6) → CLOSED; la encuesta sale al día siguiente | 11b |
| `GET /events/{id}/survey` | ADMIN, SALES | Respuestas de la encuesta en A10 | 11b |
| `POST /quotations/{id}/payments` *(existe)* | ADMIN, SALES | Acepta `kind = REFUND` solo con el evento CANCELLED y sin pasar de `events.refund_amount` | 11b |

**Atajo de B01.** "Sin recargar" se cumple con una consulta cada 5 s al resumen. No hace falta SSE ni infraestructura nueva. *Atajo: si hay muchos anfitriones a la vez, pasar a SSE.*

### 6.2 Internos (broker → core-api; firmados; fuera del OpenAPI)

| Ruta | Qué |
|---|---|
| `POST /internal/whatsapp/authorize-send` *(existe; se extiende)* | Con `kind = GUESTS` pide `guest: {invitation_id, purpose, qr_code_hash?}`, con `purpose` = INVITATION, DISHES, PASS, ANSWER, CANCEL_NOTICE o SURVEY. Reglas en la sección 8.3 |
| `POST /internal/whatsapp/guests/rsvp` | `{tenant_id, phone, tap}`. Revisa que la invitación sea de ese tenant **y** de ese teléfono. Toma `FOR UPDATE` sobre el invitado y `FOR SHARE` sobre el evento, llama a `apply_tap` y devuelve el `RsvpOutcome` |
| `POST /internal/whatsapp/guests/notes` | `{tenant_id, phone, text}` → `allergies` y `needs_high_chair` (Q8) |
| `POST /internal/whatsapp/guests/context` | `{tenant_id, phone}` → invitado, evento, EVENT_DETAILS, mesa y recinto para las dudas. "¿En qué mesa me toca?" se contesta con este dato, sin LLM: la mesa de `GUESTS.table_id` o "aún no tienes mesa asignada" (criterio del Sprint 11) |
| `POST /internal/whatsapp/guests/invitations/{id}/delivery` | `{status: SENT | DEAD, provider_message_id}` → llena `whatsapp_msg_id`. Con DEAD borra `sent_at` |
| `POST /internal/whatsapp/guests/due-surveys` *(11b)* | Lo consulta el worker del broker: encuestas que ya deben salir (Q13) |

### 6.3 Trabajos core-api → broker (`/internal/jobs`, existe)

- `SEND_GUEST_INVITATIONS {tenant_id, event_id, items: [{invitation_id, phone, vars}]}`: plantilla `invitacion_evento` con anfitriones, tipo de evento, fecha, recinto, fecha límite, pases asignados = `party_size` (C02; Q5) y dos botones de respuesta rápida con *payload* dinámico `rsvp:si:<id>` y `rsvp:no:<id>`.
- *(11b)* `SEND_CANCEL_NOTICE` (plantilla `aviso_cancelacion`, con monto y porcentaje para el anfitrión) y `SEND_SURVEY` (plantilla `encuesta_evento`).

### 6.4 RAG del bot de invitados (P-44, guardarraíl 1)

- EVENT_DETAILS se indexa como `KNOWLEDGE_CHUNKS(source_type = 'EVENTO', source_id = event_id)`. El tipo EVENTO ya existe.
- El bot de invitados busca solo en `tenant_id` y en (`EVENTO`, su evento) o (`RECINTO`, su recinto).
- **El bot comercial debe excluir `EVENTO`.** Hoy filtra solo por tenant. En cuanto existan fragmentos de eventos, un lead podría recibir datos del evento de otro cliente, como los nombres de los anfitriones o el código de vestimenta. Va con su prueba.

### 6.5 Cómo cuenta B01 (Q5)
B01 cuenta **personas**: suma `party_size`. El mockup B01 dice "Confirmados 142 de 220" con "Aforo: 220 pax".
- **Confirmados:** suma de `party_size` de las filas CONFIRMED.
- **No asistirán:** la suma de las filas DECLINED. **Pendientes:** la suma de las filas PENDING. El total es la suma de todas las filas.
- **Platillos por opción:** suma de `menu_counts[código]` en las filas CONFIRMED. Por la regla R6, el total de platillos es igual al de confirmados, así que el porcentaje por platillo se calcula sobre personas.
- **Invitaciones**, como dato aparte: filas, por estado. Es lo que se manda por WhatsApp y lo que cuenta el cupo (Q7).
- **Con alergias y con silla para bebé:** son **filas**, porque `allergies` y `needs_high_chair` son de la fila (P-44). El cuántos va en Q21.
- **Sin mesa:** personas de filas sin `table_id`.

---

## 7. Pase QR (P-41) y cancelación (P-42)

**Pase**
- Se firma `v1.<evento>.<invitado>` con la llave Ed25519 del tenant. El QR lleva el token completo y la base guarda solo `qr_code_hash` = SHA-256 del token.
- El token es **determinista**: Ed25519 da la misma firma para el mismo mensaje. Reenviar el pase da el mismo QR y el mismo hash.
- `verify` solo necesita la llave pública: revisa el formato, la firma y que el evento sea el del escáner. Lo pide el criterio "uno alterado o de otro evento se rechaza", con prueba unitaria y sin red.
- **Un pase es válido solo si:** la firma es buena, **y** el hash está en la lista de confirmados del evento que el escáner bajó, **y** el evento no está cancelado. La sección 8 muestra por qué la firma sola no basta. La lista es la que P-41 ya dice que el escáner descarga. Su formato se fija en la Fase 4 (D01 a D03).
- La imagen del pase lleva nombre, mesa, platillo y QR (C03). Con Q5 dice cuántas personas cubre y su reparto: "Familia López · 4 pases · Res ×3, Vegano ×1". Sale con un mensaje de ubicación tomado de `locations.geo_coordinates` (Op §3.3, "mapa GPS de llegada") y con el texto de alergias (decisión de MrM del 14/11/2026). La plantilla `invitacion_evento` manda `party_size` en "pases asignados" (C02).

**Un QR para N personas en la puerta (Q5; el escáner es de la Fase 4)**
- **El token no cambia: N no va en el QR.** Va en la lista del evento que el escáner baja: `{qr_code_hash, nombre, party_size, mesa, menu_counts}`. Así, si el anfitrión cambia los pases, el QR que ya tiene la familia sigue sirviendo, y R2 se mantiene: un solo pase por fila.
- **Al escanear**, el escáner muestra "Familia López · 4 pases · ya entraron 1 · mesa 8". Cada persona que entra suma 1, y con N entradas el pase deja de dejar pasar a más (`EntradasMaxN`).
- **Límite que encontró el modelo:** con **dos escáneres sin red** al mismo tiempo, cada uno solo ve sus propias entradas, y una fila de N puede entrar hasta 2N veces (sección 8.3). Sin red no hay forma de evitarlo del todo. Queda como Q19 para la Fase 4, con propuestas. En el Sprint 11 no cambia nada: el formato de la lista es lo único que se fija.

**Cancelación (11b)**, en una transacción con `SELECT … FOR UPDATE` sobre el evento:
1. Solo desde CONFIRMED.
2. `days_before = event_date − clock.tenant_today(tenant)`.
3. `refund_percentage = pricing.refund_percentage(rules.cancellation_policy_json, days_before)`. A 100, 60 y 10 días da 80 %, 50 % y 0 %.
4. `refund_amount = money(paid_total × % / 100)`.
5. `status = CANCELLED`, con quién, cuándo y el motivo. El lead se queda en WON con una nota en su bitácora (P-42).
6. Se encola `aviso_cancelacion` al anfitrión. Si `notify_guests` es verdadero, también a cada invitado con `invitations.sent_at` no nulo.
7. El reembolso lo registra después el ejecutivo como `PAYMENTS.kind = REFUND`, como en P-16.

---

## 8. Statechart: flujo del invitado y del evento

### 8.1 Diagramas (generados por el modelo; diseño final)

```mermaid
---
title: Sprint 11 · Flujo del invitado (diseño final)
---
stateDiagram-v2
    [*] --> s0
    s0: Sin invitación
    s1: Confirmado con pase
    s2: Evento cancelado o cerrado
    s3: No asistirá
    s4: Confirmado, pase en camino
    s5: Eligiendo platillo
    s6: Invitación en camino
    s7: Invitado, sin responder
    s1 --> s2: El ADMIN cancela / El coordinador cierra
    s1 --> s3: Toca No podré asistir [si se permite cambiar la respuesta]
    s4 --> s1: Llega el pase
    s4 --> s2: El ADMIN cancela / El coordinador cierra
    s4 --> s3: Toca No podré asistir [si se permite cambiar la respuesta]
    s5 --> s4: Elige platillo
    s5 --> s2: El ADMIN cancela / El coordinador cierra
    s5 --> s3: Toca No podré asistir
    s6 --> s2: El ADMIN cancela / El coordinador cierra
    s6 --> s7: Llega la invitación
    s7 --> s5: Toca Confirmar
    s7 --> s2: El ADMIN cancela / El coordinador cierra
    s7 --> s3: Toca No podré asistir
    s3 --> s1: Elige platillo [si se permite cambiar la respuesta]
    s3 --> s4: Elige platillo [si se permite cambiar la respuesta]
    s3 --> s2: El ADMIN cancela / El coordinador cierra
    s0 --> s2: El ADMIN cancela / El coordinador cierra
    s0 --> s6: Enviar invitaciones
```

```mermaid
---
title: Sprint 11/11b · Flujo del evento (diseño final)
---
stateDiagram-v2
    [*] --> s0
    s0: Confirmado (anticipo pagado)
    s1: Cancelado, reembolso por registrar
    s2: Cancelado, reembolso registrado
    s3: Cerrado
    s4: Cerrado, encuesta enviada
    s5: Cancelado sin reembolso (0 %)
    s1 --> s2: El ejecutivo registra el reembolso
    s3 --> s4: Al día siguiente sale la encuesta
    s0 --> s5: El ADMIN cancela
    s0 --> s1: El ADMIN cancela
    s0 --> s3: El coordinador cierra
```

```mermaid
---
title: Fase 4 · Puerta con un pase de N personas (1 escáner, diseño final)
---
stateDiagram-v2
    [*] --> s0
    s0: Sin pase válido
    s1: Entraron algunos de la fila
    s2: Entraron todos los de la fila
    s3: Pase válido, nadie ha entrado
    s1 --> s2: El escáner 1 deja pasar a una persona
    s1 --> s0: El ADMIN cancela / Toca No podré asistir [si se permite cambiar la respuesta]
    s2 --> s0: El ADMIN cancela / Toca No podré asistir [si se permite cambiar la respuesta]
    s3 --> s1: El escáner 1 deja pasar a una persona
    s3 --> s2: El escáner 1 deja pasar a una persona
    s3 --> s0: El ADMIN cancela / Toca No podré asistir [si se permite cambiar la respuesta]
    s0 --> s1: Elige platillo [si se permite cambiar la respuesta]
    s0 --> s2: Elige platillo [si se permite cambiar la respuesta]
    s0 --> s3: Elige platillo [si se permite cambiar la respuesta] / Llega el pase
```

El diagrama de la puerta muestra que un "No podré asistir" o una cancelación invalidan el pase aunque ya haya entrado parte de la fila, y que un nuevo "Confirmar" lo vuelve a validar. Eso depende de Q2. Q20 pregunta si la respuesta se congela cuando alguien de la fila ya entró. El diagrama no dibuja "El anfitrión cambia los pases", porque solo pasa antes de que entre alguien. Tampoco dibuja "Cambia el platillo de una persona" en el del invitado: no cambia el estado que ve el lector y se queda dentro de "Confirmado con pase".

El diagrama del invitado no dibuja los reintentos del proveedor ("Meta rechaza el envío"), porque no cambian el estado que ve el lector. Tampoco dibuja los toques que el core-api no acepta: esos toques no cambian nada. Las flechas "[si se permite cambiar la respuesta]" dependen de la pendiente Q2.

### 8.2 Reglas y cómo las cumple el diseño

| # | Regla | Cómo se cumple |
|---|---|---|
| R1 | **Sin CONFIRMED no hay pase** (`SinPaseSinConfirmar`) | (a) Solo `apply_tap(PickDish)` pone CONFIRMED y llena `qr_code_hash`, en la misma transacción. DECLINED lo vuelve NULL. (b) `authorize-send` con `purpose = PASS` pide `rsvp_status = CONFIRMED` **y** que `qr_code_hash` sea el del pase que se va a mandar, bajo `FOR SHARE` del invitado. (c) En la puerta, el pase vale solo si su hash está en la lista de confirmados |
| R2 | **Una fila tiene a lo más un pase válido**, aunque cubra N personas (`UnSoloPaseValido`) | `UNIQUE(invitations.guest_id)` + un solo `qr_code_hash` por invitación + token determinista. Aunque el invitado toque dos veces, el token es el mismo. N vive en la lista, no en el token, así que cambiar los pases no da otro QR |
| R3 | **Un evento CANCELLED no manda invitaciones ni pases** (`CanceladoNoEnvia`) | `authorize-send` (GUESTS) toma `FOR SHARE` sobre el evento y exige `accepts_guest_messages(event)`. `cancel` toma `FOR UPDATE`. Toda autorización queda antes o después de la cancelación, nunca en medio. Lo que llega después sale SKIPPED, sin reintento. `apply_tap` también se niega con `EVENT_NOT_OPEN` |
| R3b | **Todo invitado que recibió la invitación recibe el aviso** si el ADMIN eligió avisar (`AvisoATodoInvitado`) | `sent_at` se escribe **al autorizar**, bajo el mismo candado, no al llegar la respuesta del proveedor. Si el envío termina DEAD, se borra |
| R4 | **Reembolso 80/50/0 % por días** (`Reembolso80_50_0`) | Los días se cuentan con `clock.tenant_today` (DEC 05/11/2026), nunca con `date.today()`. El porcentaje sale de `pricing.refund_percentage` con `cancellation_policy_json` |
| R4b | **Un evento cancelado no manda encuesta** (`CanceladoSinEncuesta`) | La encuesta solo sale de CLOSED, y CLOSED y CANCELLED se excluyen |
| R5 | **RSVP en 2 toques como máximo**, también con N personas (`RsvpEnDosToques`) | Toque 1: [Confirmar asistencia] en la plantilla. Toque 2: el **botón** del platillo, que vale para toda la fila, y con él sale el pase. El reparto por persona y las alergias son opcionales, después del pase. Los platillos van como **botones de respuesta**, hasta 3 por mensaje, y no como lista (Q4, decidido). El modelo lo prueba con N = 2 |
| R6 | **Un platillo por persona** (`UnPlatilloPorPersona`, Q5): con CONFIRMED, `sum(menu_counts) = party_size`; si no, `menu_counts` está vacío. Es lo que hace que B01 cuadre | (a) PickDish pone a los N en un platillo. (b) MovePerson **mueve** a una persona: resta del platillo del grupo y suma al otro, nunca suma sola. (c) Decline vacía `menu_counts`. (d) El PATCH de B03 rechaza un reparto que no suma los pases (`MENU_COUNTS_MISMATCH`). En la base se agrega `CHECK` de que `menu_counts` sea un objeto; la suma la revisa `guest_flow`, porque un CHECK no suma un JSON |
| R7 | **Un pase de N deja entrar a N como máximo** (`EntradasMaxN`, Q5) | La lista del escáner trae `party_size`, y cada entrada suma 1 contra ese tope. Se cumple con **un** escáner, o con varios mientras tengan red. Con varios **sin red**, no (sección 8.3 y Q19) |

### 8.3 Caminos que rompían una regla y cómo se corrigieron

El modelo se corrió primero sin las guardas (v0) y después con ellas (v1). Los caminos son los más cortos que encontró la búsqueda (`docs/sprint11/reporte_modelo.txt`).

| Regla | Camino (v0 o variante) | Corrección en el diseño |
|---|---|---|
| R1 | Enviar → sale → llega → Confirmar → elige platillo → **No podré asistir**. El hash del pase se queda con DECLINED | DECLINED borra `qr_code_hash` en la misma transacción (`GUARDA_RSVP`) |
| R1 | (escáner que solo revisa la firma) … elige platillo → **sale el pase → No podré asistir → llega el pase**. El invitado trae un pase con firma buena y ya no está confirmado | La validez en la puerta = firma **y** hash en la lista de confirmados **y** evento no cancelado. La firma sola no basta porque el token es determinista y no se puede revocar |
| R2 | (escáner que solo revisa la firma y token con número aleatorio) Confirmar → platillo → llega el pase → **platillo otra vez** → llega otro pase. Hay dos pases válidos | El token determinista de P-41, sin número aleatorio, más la lista: solo vale el hash actual |
| R3 | Enviar → **el ADMIN cancela** → sale la invitación. El trabajo ya estaba en la cola del broker | `authorize-send` revisa el estado del evento bajo candado en cada mensaje, no solo al encolar (`GUARDA_EVENTO`) |
| R3b | Enviar → sale la invitación → **el ADMIN cancela** → llega la invitación. Al cancelar, `sent_at` seguía vacío, así que ese invitado no recibe el aviso | `sent_at` se escribe al autorizar (`SENT_AT_AL_AUTORIZAR`) |
| R4 | El ADMIN cancela **a 91 días, después de las 18:00** con `date.today()` en UTC: cuenta 90 días y da 50 % en vez de 80 % | Contar con `clock.tenant_today` (`DIA_DEL_SALON`) |
| R5 | (platillos en **lista** interactiva) Confirmar → **abre la lista** → elige → llega el pase: **3 toques**. También rompe el "< 3 clics" del Operativo §4 | Platillos como botones de respuesta. Con 4 opciones (Op §2.4: Carne, Pescado, Vegano, Infantil) se mandan 2 mensajes (3 + 1) y siguen siendo 2 toques. Ver Q4 |

| R6 (Q5) | Confirmar → platillo → **No podré asistir**. `menu_counts` se queda con 2 platillos de una fila que ya no viene, y B01 los sigue contando | Decline vacía `menu_counts` (`BORRA_PLATILLOS_AL_DECLINAR`) |
| R6 (Q5) | Confirmar → platillo → **"cambia el platillo de una persona"** leído como "+1 Vegano": hay 3 platillos para 2 personas | El toque mueve a una persona; no suma (`CAMBIO_MUEVE_UNO`) |
| R6 (Q5) | Confirmar → platillo → **el anfitrión cambia los pases** de 2 a 1 y el reparto se queda en 2 | El PATCH de los pases pide el reparto nuevo y valida la suma (`REPARTE_AL_CAMBIAR_PASES`) |
| R7 (Q5) | (dos escáneres sin red) … el anfitrión baja la fila a 1 pase → llega el pase → **el escáner 1 deja pasar a una persona → el escáner 2 deja pasar a otra**: entran 2 con un pase de 1 | **No se corrige en el Sprint 11; es de la Fase 4.** Sin red, dos escáneres no pueden saber uno del otro. Propuestas en Q19 |

**Con todas las guardas (v1) y un escáner, las 9 reglas se cumplen** en las cuatro combinaciones que se probaron: con y sin permiso de cambiar la respuesta, y con token determinista y aleatorio. Las corridas exploraron entre 11,222 y 38,863 estados (medido). La de v0 exploró 167,578. Las 9 reglas son las 7 de antes más R6 y R7 de Q5.

### 8.4 Lo que el modelo deja fuera
- **Una sola fila y un solo evento.** La fila cubre 1 o 2 personas, que pueden elegir entre 2 platillos. La concurrencia entre filas no cambia ninguna regla, porque cada fila tiene su candado.
- **La puerta, simplificada:** cada escaneo deja pasar a una persona, y "sincronizar" junta de golpe las entradas de todos los escáneres.
- **Días como valores sueltos** (100, 91, 90, 60, 30, 29, 10 y 0), cada uno a mediodía o después de las 18:00. No modela el paso del tiempo.
- **El escáner de la Fase 4 solo como regla de validez.** No modela cuándo baja la lista: si baja antes de una cancelación o de un "No podré asistir", la puerta sin red no se entera (Q11).
- **La fecha límite de RSVP y la encuesta por dentro** (Q3, Q13).
- **Un pase que ya llegó no se puede borrar del teléfono.** Por eso la validez vive en la lista y no en el mensaje.

### 8.5 Cómo se vuelve a generar
- Lo que se corrió: `cd docs/sprint11 && python -I modelo_s11.py . > reporte_modelo.txt`, que tarda unos 40 s en esta PC. Es una búsqueda en anchura en Python, espejo de `Sprint11.tla`, y escribe `flujo_invitado.mmd`, `flujo_evento.mmd` y `flujo_puerta.mmd`. La vista de TLC para la puerta es `vista_puerta.mjs`.
- **TLC no se corrió.** No está instalado en esta PC y el skill lo baja con mise (`tla2tools.jar` 1.7.4 de GitHub), lo que necesita el permiso de MrM para la descarga. Ya con el jar:
  `TLA2TOOLS=<ruta>/tla2tools.jar JAVA=java node --disable-warning=ExperimentalWarning <pstack>/skills/statechart/scripts/statechart.ts docs/sprint11/Sprint11.tla --config docs/sprint11/Sprint11.cfg --view docs/sprint11/vista_invitado.mjs --out <carpeta nueva fuera del repo>`. Para el flujo del evento se cambia la vista por `vista_evento.mjs`.
- Cuando exista el código, cada camino de la tabla 8.3 se vuelve una prueba que lo recorre paso por paso contra el core-api (skill statechart, "replay").

### 8.6 Pruebas que salen de aquí (criterios del Sprint 11)
- `apply_tap`: una tabla que recorre cada estado con cada toque, junto con los caminos de 8.3.
- `passes`: firmar y verificar solo con la llave pública y sin red; un pase alterado, uno de otro evento y uno con firma de otro tenant se rechazan.
- Concurrencia: cancelar mientras sale una invitación da SKIPPED o aviso, nunca una invitación sin aviso. Es el mismo patrón que `test_enlace_del_anfitrion_dos_usos_*`.
- Playwright cuenta 2 toques en el simulador, con una fila de 1 pase y con una de 4. El simulador dibuja los platillos como botones, igual que Meta.
- Q5: después de cualquier secuencia de PickDish, MovePerson, Decline y PATCH, `sum(menu_counts) == party_size` con CONFIRMED y `menu_counts == {}` sin CONFIRMED. B01 suma personas, y la importación lee la columna "pases".
- El bot comercial nunca recupera un fragmento EVENTO.

---

## 9. Pendientes para MrM (los documentos no lo dicen)

| # | Pregunta | Propuesta mientras tanto |
|---|---|---|
| Q1 | Nombres de `events.status`. P-42 solo nombra CANCELLED | CONFIRMED (SRS §4: "Evento confirmado"), CLOSED (A10, "Cerrar evento") y CANCELLED |
| Q2 | ¿El invitado puede **cambiar su respuesta** con los botones viejos: declinar después de confirmar, confirmar después de declinar o cambiar de platillo? | El diseño cumple las reglas con las dos respuestas (modelo v1). Propuesta: sí se permite mientras el evento esté CONFIRMED y antes de la fecha límite. Si confirma de nuevo, recibe el mismo pase |
| Q3 | ¿Qué pasa con un toque **después de la fecha límite** de RSVP? | Queda en una sola función (`apply_tap`, razón `RSVP_CLOSED`). No se fija hasta que MrM decida |
| ~~Q4~~ ✅ | **Resuelta por MrM el 21/11/2026: botones**, hasta 3 por mensaje, con etiqueta de 20 caracteres como máximo (DECISIONES). Texto original: **Platillos: botones o lista.** En WhatsApp, una lista pide tocar "Ver opciones" y luego el platillo, así que son 3 toques. Eso rompe el "< 3 clics" del Op §4 y los 2 toques que MrM decidió. *Inferido de cómo funciona la app de WhatsApp, no medido: hay que verlo en un teléfono real con el número de prueba de Meta.* Además, el título de un botón tiene 20 caracteres como máximo y una fila de lista 24 ("Medallón de Res al Oporto" tiene 25) | Botones de respuesta, hasta 3 por mensaje (4 platillos = 2 mensajes). Cada opción tiene `button` (≤ 20) y `name` completo en el texto. Hasta 10 platillos. MrM aprobó que esto extiende la "lista interactiva" del PLAN §4 y del mockup C02b. Falta confirmar en un teléfono real que la lista pide el toque extra |
| ~~Q5~~ ✅ | **Resuelta por MrM el 21/11/2026: varios pases por fila.** Una fila cubre N personas, con un solo pase QR y un platillo por persona. Diseño: `party_size` y `menu_counts` (§5.1); toque 2 para toda la fila y reparto opcional por persona (§3); B01 cuenta personas (§6.5); la puerta usa N de la lista (§7). Reglas R6 y R7 (§8) | — |
| Q6 | ✅ **Todo o nada: resuelta por MrM el 21/11/2026.** Siguen abiertas: ¿volver a subir agrega o reemplaza? ¿Plantilla para descargar (la muestra B03)? ¿"Agregar invitado" a mano o borrar invitados (B03)? | Volver a subir solo agrega (un teléfono repetido es error). Sin plantilla, sin alta manual y sin borrado hasta que MrM lo pida: no están en los documentos |
| ~~Q7~~ ✅ | **Resuelta por MrM el 21/11/2026:** el lote que pasa el cupo se rechaza completo, y se ve cuántas invitaciones faltan para el cupo (§6.1) | — |
| Q8 | **Texto libre después del pase:** ¿cómo distingue el bot una alergia de una duda ("¿dónde me estaciono?")? | Si es pregunta (lleva "?" o empieza con qué, dónde, cuándo, cómo, cuál o a qué hora), va a las dudas. Si no, se guarda en `allergies`. "silla", "bebé" o "periquera" marcan `needs_high_chair`. Se confirma con un "Anotado" |
| Q9 | Un teléfono que es **lead e invitado**, o invitado de **dos eventos**: ¿qué bot contesta? | Los toques `rsvp:*` siempre van al flujo del invitado. El texto libre va al bot de invitados si el número es invitado de un evento CONFIRMED que todavía no pasa; si son varios, el más próximo. Si no, va al bot comercial |
| Q10 | ¿El pase se **reenvía** si el anfitrión cambia la mesa después de confirmado? | No se reenvía solo. El QR no lleva la mesa, así que sigue sirviendo, y la puerta muestra la mesa de la lista (Op §2.5) |
| Q11 | Fase 4: ¿cuándo baja el escáner la lista de confirmados y qué hace con un cambio posterior sin red? | Fuera del Sprint 11. La validez queda definida como firma + lista + evento no cancelado |
| Q12 | Después de cancelar: ¿el evento sale en A04 y A01? ¿El anfitrión sigue entrando a B01? ¿Qué contesta el bot si un invitado toca un botón viejo? ¿Se puede cancelar un evento cuya fecha ya pasó? | A04 y A01 no lo cuentan como fecha ocupada y A04 lo muestra tachado. El HOST sigue entrando, en solo lectura. El bot contesta "Este evento fue cancelado; si tienes dudas, escribe al salón" (texto por aprobar). Solo se cancela antes de la fecha |
| Q13 | Encuesta: ¿a qué hora sale "al día siguiente"? ¿Cómo se contestan 3 calificaciones de 1 a 5 por WhatsApp, si son 5 opciones y un mensaje lleva 3 botones? | Sale a las 10:00 de la zona del salón. El formato de las respuestas se decide en el 11b |
| Q14 | A10: ¿la asistencia real se captura a mano mientras no hay escáner (Fase 4)? ¿"Generar cargo final y enviar al cliente" (A10) entra? | Se captura a mano en la Fase 3. El cargo final no entra: el Op §2.6 dice "contabiliza", no que se cobre por la plataforma |
| Q15 | Rotación de la llave del pase: si se cambia, cambian todos los QR | Sin rotación en el Sprint 11, igual que la llave Fernet única (DEC Sprint 9) |
| Q16 | P-45 (borrar teléfonos y conversaciones 90 días después del evento): ¿en qué sprint? | Al cierre del 11b, sobre los eventos CLOSED y CANCELLED |
| **Q17** *(nueva, Q5)* | ¿Una fila de 4 puede confirmar a **menos** personas desde WhatsApp ("vamos 3")? Preguntar cuántos vienen sería un toque más | En el Sprint 11, no: Confirmar vale por los N. El anfitrión baja los pases en B03. Si se quiere desde WhatsApp, sería un toque opcional después del pase, como el reparto |
| **Q18** *(nueva, Q5)* | ¿Cuántos pases puede tener una fila como máximo? | 20 (`CHECK`). Con más, el reparto por persona pide demasiados toques |
| **Q19** *(nueva, Q5, Fase 4)* | **Dos escáneres sin red** pueden dejar entrar 2N con un pase de N (camino en §8.3). ¿Cómo se opera la puerta? | (a) Un solo escáner por evento cuando no hay red; (b) con varios, sincronizar en cuanto haya red y avisar en D03 y al anfitrión si una fila pasó de N; (c) repartir los N entre escáneres (no se recomienda: una familia no llega por una sola puerta). Propuesta: (a) + (b) |
| **Q20** *(nueva, Q5)* | ¿Se congela la respuesta cuando alguien de la fila ya entró? Hoy, un "No podré asistir" el día del evento invalida el pase aunque ya haya entrado parte de la fila | Sí: después de la primera entrada, `apply_tap` no acepta Decline ni cambios de pases (razón `ALREADY_CHECKED_IN`). Necesita que la Fase 4 avise de las entradas al core-api |
| **Q21** *(nueva, Q5)* | Alergias y silla para bebé son de la **fila** (P-44: `allergies` texto, `needs_high_chair` sí/no). ¿Hace falta saber **cuántas** sillas para bebé por fila? | Se queda como sí/no y el número va en el texto de alergias. Si se pide el número, `needs_high_chair` pasaría a entero, lo que cambia P-44 |
| **Q22** *(nueva, Q5)* | ¿Se aprueba el reparto por persona con botones opcionales después del pase (§3)? | Es la propuesta del diseño, probada en el modelo (R5 y R6). La alternativa es que el anfitrión lo haga en B03, o pedirlo por texto (riesgo de Q8) |
| **Q23** *(nueva, Q5)* | Al importar, ¿se avisa si la suma de pases pasa el aforo contratado (`events.max_capacity` + tolerancia, Op §3.1)? | Se avisa en B03 y no se bloquea, como el aviso de duplicados de leads |

---

## 10. Lo que este diseño no cambia
- Las tablas y los atributos del SRS §4 (GUESTS, INVITATIONS, EVENTS, BUSINESS_RULES) se conservan con sus nombres. Solo se agregan columnas, y `qr_code_hash` acepta NULL mientras no hay pase.
- El webhook del SRS §5 sigue en el broker (P-38).
- El motor de reglas no cambia: la cancelación usa `pricing.refund_percentage` tal como está.
