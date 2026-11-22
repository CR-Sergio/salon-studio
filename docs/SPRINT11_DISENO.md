# Diseño del Sprint 11 · Invitados, RSVP, pase QR, datos del evento y cancelación

> **Estado: DISEÑO para revisión de MrM (21/11/2026). Todavía no hay código.**
> **Actualizado el 21/11/2026** con las decisiones de MrM sobre Q4, Q5, Q6 y Q7 (`docs/DECISIONES.md`, "Decisiones de MrM para el Sprint 11"). El cambio grande es **Q5: una fila de GUESTS cubre N personas**, con un solo pase QR y un platillo por persona. Cambian las secciones 3, 4, 5, 6, 7 y 8, y la 9 suma preguntas nuevas.
> **Segunda actualización, 21/11/2026,** con las respuestas de MrM a Q1-Q3, Q6, Q8-Q17, Q20 y Q22. Cambian:
> - **Q2:** se puede cambiar la respuesta, y al volver a confirmar se recibe el mismo pase.
> - **Q3:** después de la fecha límite los toques se rechazan y se anotan; columnas nuevas en `guests`.
> - **Q8:** un clasificador con el modelo de lenguaje, módulo nuevo en el broker.
> - **Q20:** la respuesta se congela después de la primera entrada.
> - **Q16:** P-45 entra al cierre del 11b.
>
> El modelo ahora **se revisa con TLC real** (TLC 2.19, `tla2tools.jar` 1.7.4) y tiene 14 reglas (sección 8). La sección 9 marca las resueltas y suma Q24 a Q27.
> Base: SRS v5.0 (§3, §4, §5, §6 Fase 3), Definición Operativa v1.0 (§2.4, §2.5, §2.6, §3.1, §3.3, §4),
> `docs/PLAN_FASE3.md` (§4, §7, §10 Sprint 11, §11) y `docs/DECISIONES.md` (P-41, P-42, P-44, P-47 y las decisiones del 14/11/2026).
> Todo lo que los documentos no dicen está en la **sección 9 como pendiente**. El modelo y los diagramas están en `docs/sprint11/`.
> **Sprint 11b (22/11/2026):** su diseño está en `docs/SPRINT11B_DISENO.md`, que reemplaza aquí lo del 11b (§5.2, las filas 11b de §6.1 y §6.2, y "Cancelación" de §7). Su §9 lista lo que cambia frente a este documento.

**Objetivo.** Dejar fijos los tipos, los módulos, los endpoints y las migraciones de P-47 (estados del invitado), P-41 (pase QR Ed25519), P-44 (EVENT_DETAILS y GUESTS) y P-42 (cancelación) antes de escribir código. El flujo del invitado y el del evento se revisaron con TLC contra 14 reglas.

---

## 1. Alcance: Sprint 11 y Sprint 11b

El plan marca el Sprint 11 como cargado: tiene 6 frentes y un riesgo "Alta" (PLAN_FASE3 §11). Por eso este diseño ya lo parte como dice el plan: **RSVP, QR y dudas van primero**, y A10 y la cancelación pasan al Sprint 11b.

| Sprint | Qué entra | Migración |
|---|---|---|
| **11** | B03 (importar .xlsx), invitaciones masivas, RSVP en 2 toques, pase QR Ed25519 (P-41), B01 con contadores, bot de dudas con los datos del evento (P-44), datos del evento (EVENT_DETAILS) y mesas mínimas (EVENT_TABLES) | `0025` |
| **11b** | A10: cierre del evento y encuesta (Op §2.6), y cancelación con reembolso (P-42). Al cierre del 11b, el borrado de los 90 días (P-45, **Q16**) sobre los eventos CLOSED y CANCELLED | `0026` |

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

class EventStatus(str, enum.Enum):       # P-42 (CANCELLED) · Op §2.6 (CLOSED) · Sprint 11b · Q1 (MrM 21/11/2026)
    CONFIRMED = "CONFIRMED"              # SRS §4 EVENTS: "Evento confirmado"
    CLOSED = "CLOSED"; CANCELLED = "CANCELLED"

class LateTap(str, enum.Enum):           # Q3 · qué tocó el invitado después de la fecha límite (B01 lo muestra)
    CONFIRM = "CONFIRM"; DECLINE = "DECLINE"; DISH = "DISH"; MOVE = "MOVE"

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
    reason: Literal["EVENT_NOT_OPEN",      # Q12: "Este evento fue cancelado; si tienes dudas, escribe al salón"
                    "RSVP_CLOSED",         # Q3: "La fecha para confirmar ya pasó. Escríbele a los anfitriones."
                    "ALREADY_CHECKED_IN",  # Q20: alguien de la fila ya entró; la respuesta no cambia
                    "UNKNOWN_DISH", "NOBODY_LEFT_TO_MOVE"] | None
    late_tap: LateTap | None             # Q3: con RSVP_CLOSED, el router lo guarda en guests.late_rsvp_*
    messages: list[OutboundMessage]      # textos, botones, imagen del pase, ubicación

# El orden de los rechazos en apply_tap: EVENT_NOT_OPEN, luego RSVP_CLOSED, luego ALREADY_CHECKED_IN.
# Q2: ALREADY_ANSWERED desaparece. Con el evento CONFIRMED y antes de la fecha límite, todo cambio se acepta.

# broker/app/guest_notes.py · Q8 (MrM 21/11/2026)
class NoteKind(str, enum.Enum):
    ALLERGY = "ALLERGY"; HIGH_CHAIR = "HIGH_CHAIR"; QUESTION = "QUESTION"; OTHER = "OTHER"

class NoteClassification(BaseModel):     # la salida estructurada que se le pide al modelo de lenguaje
    kind: NoteKind
    detail: constr(max_length=120) | None   # "alergia a nueces"; lo que se guarda y se repite en "Anoté: …"
    source: Literal["LLM", "KEYWORDS"]      # KEYWORDS solo si el modelo no contestó o contestó algo inválido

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
- **Por qué así:** es determinista, igual que los botones de RSVP, y no hay que interpretar texto libre. La alternativa era "escríbenos '2 res y 2 vegano'", que pide entender el texto con el riesgo de Q8. **Aprobado por MrM (Q22, 21/11/2026).**

**Cambiar la respuesta, fecha límite y entrada (Q2, Q3 y Q20; MrM 21/11/2026).**
- **Q2.** Con el evento CONFIRMED y antes de `EVENT_DETAILS.rsvp_deadline`, el invitado puede declinar después de confirmar, confirmar después de declinar o cambiar de platillo con los botones que ya tiene.
  - Volver a confirmar da **el mismo pase**: el mismo token y el mismo `qr_code_hash`. El token es `sign(evento, invitado)`, determinista, así que nunca existe un segundo pase válido. TLC lo revisa con `MismoPaseAlReconfirmar`.
- **Q3.** Después de la fecha límite, **todo** toque `rsvp:*` se rechaza sin cambiar nada (`RSVP_CLOSED`) y el bot contesta "La fecha para confirmar ya pasó. Escríbele a los anfitriones.". Esto incluye Confirmar, No podré asistir, el platillo y el reparto opcional. También incluye a un invitado ya confirmado que toca Confirmar para recibir su pase otra vez (ver Q24).
  - El intento se anota en `guests.late_rsvp_at` y `guests.late_rsvp_tap` (§5.1), y B01 lo muestra (§6.5).
  - Sin `rsvp_deadline` no hay fecha límite.
  - La fecha se compara con `clock.tenant_today`: el toque se acepta todavía el día de la fecha límite y se rechaza desde el día siguiente.
- **Q20.** Después de la primera entrada de alguien de la fila, la respuesta ya no cambia (`ALREADY_CHECKED_IN`): ni Decline, ni platillo, ni reparto, ni pases en B03. Que el reparto también se congele es lectura de este diseño (ver Q26). El pase sigue sirviendo para el resto de la fila.
  - Las entradas llegan con la Fase 4. Hasta entonces `apply_tap` recibe `checked_in = False`. *Atajo: la Fase 4 agrega el conteo de entradas por fila y el router lo pasa.*

**Tamaño del token (inferido, no medido).** 2 + 1 + 22 + 1 + 22 + 1 + 86 = **135 caracteres**: dos UUID de 16 bytes y una firma de 64 bytes, en base64url sin relleno. El plan decía "unos 120". El QR sigue siendo pequeño (versión 7 u 8 con corrección M).

---

## 4. Módulos y quién es dueño de qué

| Módulo | Servicio | Dueño de | Puro |
|---|---|---|---|
| `app/guest_flow.py` | core-api | La **única** función de transición de la fila: `apply_tap(guest, invitation, event, details, tap, today, checked_in) -> RsvpOutcome` y `accepts_guest_messages(event) -> bool`. `today` es `clock.tenant_today` y decide la fecha límite (Q3); `checked_in` congela la respuesta (Q20). Es el diagrama de la sección 8 escrito como tabla. Con Q5 también es dueña de `menu_counts`: PickDish lo llena con N, MovePerson mueve a una persona y Decline lo vacía. Nadie más lo escribe, salvo el PATCH de B03 (sección 6), que lo valida con la misma regla `sum(menu_counts) == party_size` | Sí |
| `app/passes.py` | core-api | `sign(private_key, event_id, guest_id) -> str`, `verify(public_key, token, event_id) -> UUID` (lanza `InvalidPass`), `qr_hash(token) -> str` (SHA-256 en hex), `ensure_tenant_keys(db, tenant)` y la imagen del pase (Pillow + `segno`, ya instalados) | Casi todo |
| `app/guest_import.py` | core-api | Leer el .xlsx (`openpyxl`, MIT, **dependencia nueva**) y validar cada fila → `list[GuestImportRow] | list[ImportError_]` | Sí |
| `app/routers/events.py` | core-api | Rutas del portal: eventos, datos del evento, invitados, envío de invitaciones, resumen de RSVP; en 11b, cancelar y cerrar | No |
| `app/routers/guest_tools.py` | core-api | Rutas internas firmadas para el broker (RSVP, notas, contexto, entrega) | No |
| `app/event_lifecycle.py` | core-api · 11b | `quote_cancellation`, `cancel(event, reason, notify_guests, by)` y `close(...)`, con candado `FOR UPDATE` sobre el evento | La cotización sí |
| `app/routers/whatsapp.py` (`authorize-send`) | core-api | La **puerta** de todo envío. Para `kind = GUESTS` también revisa el evento y el invitado bajo candado (sección 8.3) | No |
| `app/guests_bot.py` | broker | Enrutar lo que entra en modo WHATSAPP_INVITADOS. Los toques `rsvp:*` van al core-api. El texto libre pasa por `guest_notes.classify`: QUESTION va a las dudas (RAG); ALLERGY y HIGH_CHAIR van a `/guests/notes`, y el bot contesta lo que guardó; OTHER recibe una respuesta corta (Q27). Qué bot contesta a un número que es lead e invitado sigue Q9 | No |
| `app/guest_notes.py` *(nuevo, Q8)* | broker | `classify(text, llm) -> NoteClassification`. Pide al modelo de lenguaje una salida estructurada con el esquema de `NoteClassification`. Si el modelo no contesta en 5 s (inferido, por medir), falla o da un JSON inválido, usa el respaldo de palabras clave: "?" o qué/dónde/cuándo/cómo/cuál/a qué hora al inicio = QUESTION; silla, bebé o periquera = HIGH_CHAIR; alérgico, alergia o "no puede comer" = ALLERGY; lo demás, OTHER. `reply(c)` arma "Anoté: alergia a nueces" o "Anoté: silla para bebé" | Sí, salvo la llamada al modelo |
| `app/llm.py` *(se extiende, Q8)* | broker | `chat(messages, busy, schema=None)`. Con `schema`, Ollama manda `format = schema` y la nube manda `response_format = {type: json_schema}`. `FakeLLM` devuelve la clase que trae la frase de prueba, para Playwright | No |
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
| `guests` | `late_rsvp_at timestamptz NULL` y `late_rsvp_tap` enum `late_tap` (CONFIRM/DECLINE/DISH/MOVE) `NULL`: el último toque que llegó después de la fecha límite. Lo escribe solo el router de RSVP con `RsvpOutcome.late_tap`. B01 lo muestra. Se eligieron columnas y no una tabla: B01 solo necesita el último intento de cada fila | **Q3** (MrM 21/11/2026) |
| `guests` | `phone` se guarda en E.164. Índice único parcial `uq_guests_event_phone (event_id, phone) WHERE phone IS NOT NULL` | Plan Sprint 11 ("duplicados"); el bot encuentra al invitado por su número |
| `guests` | `table_id` pasa a FK compuesta `(event_id, table_id) → event_tables(event_id, id)`, `ON DELETE SET NULL (table_id)`: la base no deja poner a un invitado en una mesa de otro evento | P-44 · SRS §4 `table_id` |
| `event_tables` *(nueva)* | `id`, `event_id` FK, `number Integer`, `name String(60) NULL`, `UNIQUE(event_id, number)`, `UNIQUE(event_id, id)`. La Fase 4 le agrega la geometría | P-44 |
| `event_details` *(nueva)* | `event_id` PK/FK, `host_names`, `reception_time Time`, `dress_code Text`, `parking Text`, `menu_options JSONB` (lista de `MenuOption`), `rsvp_deadline Date`, `updated_at`. La dirección y el mapa **no se copian**: salen de `locations.address` y `locations.geo_coordinates` (SRS §4, PostGIS) | P-44 |
| `invitations` | `qr_code_hash` pasa a **NULL** hasta que el invitado confirma (sigue `UNIQUE`). `UNIQUE(guest_id)`: una invitación por invitado. Con Q2, al volver a confirmar se escribe **el mismo** hash, porque el token es determinista. `confirmed_at` (SRS §4) se escribe con cada CONFIRMED y se borra con DECLINED | SRS §4 · P-41 · R2 · Q2 |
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
- Calendario A04 (`calendar.py:44`) y "Eventos del mes" de A01 (`dashboard.py:92`, `:101`): con Q12 (aprobada) no cuentan un CANCELLED como fecha ocupada, y A04 lo muestra tachado.
- B01 y B03 con el evento CANCELLED: el HOST sigue entrando, en solo lectura (Q12).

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
| `GET /events/{id}/rsvp-summary` | ADMIN, SALES, HOST | B01 cuenta **personas** (sección 6.5) y lista los intentos después de la fecha límite (Q3). Lo consulta cada 5 s (abajo) | 11 |
| `GET /events/{id}/cancellation` | ADMIN | Vista previa de `CancellationQuote` para el diálogo de A10 | 11b |
| `POST /events/{id}/cancel` | ADMIN | `{reason, notify_guests}` → sección 7. 409 si no está CONFIRMED, y 409 `EVENT_DATE_PASSED` si la fecha del evento ya pasó (Q12) | 11b |
| `POST /events/{id}/close` | ADMIN, SALES | Cierre y conciliación (Op §2.6) → CLOSED; la encuesta sale al día siguiente | 11b |
| `GET /events/{id}/survey` | ADMIN, SALES | Respuestas de la encuesta en A10 | 11b |
| `POST /quotations/{id}/payments` *(existe)* | ADMIN, SALES | Acepta `kind = REFUND` solo con el evento CANCELLED y sin pasar de `events.refund_amount` | 11b |

**Atajo de B01.** "Sin recargar" se cumple con una consulta cada 5 s al resumen. No hace falta SSE ni infraestructura nueva. *Atajo: si hay muchos anfitriones a la vez, pasar a SSE.*

### 6.2 Internos (broker → core-api; firmados; fuera del OpenAPI)

| Ruta | Qué |
|---|---|
| `POST /internal/whatsapp/authorize-send` *(existe; se extiende)* | Con `kind = GUESTS` pide `guest: {invitation_id, purpose, qr_code_hash?}`, con `purpose` = INVITATION, DISHES, PASS, ANSWER, CANCEL_NOTICE o SURVEY. Reglas en la sección 8.3 |
| `POST /internal/whatsapp/guests/rsvp` | `{tenant_id, phone, tap}`. Revisa que la invitación sea de ese tenant **y** de ese teléfono. Toma `FOR UPDATE` sobre el invitado y `FOR SHARE` sobre el evento, llama a `apply_tap` y devuelve el `RsvpOutcome` |
| `POST /internal/whatsapp/guests/notes` | `{tenant_id, phone, kind, detail}`, con `kind` = ALLERGY o HIGH_CHAIR, ya clasificado por `guest_notes` en el broker (Q8). ALLERGY **agrega** `detail` a `allergies` (separado por "; ") y no borra lo anterior; HIGH_CHAIR pone `needs_high_chair = true`. Devuelve lo guardado para que el bot conteste "Anoté: …" |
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
- **Intentos después de la fecha límite (Q3):** filas con `late_rsvp_at` no nulo, con el nombre, qué tocaron (`late_rsvp_tap`) y cuándo. El anfitrión ve quién quiso responder tarde. La fila no cambia (ver Q25).

---

## 7. Pase QR (P-41) y cancelación (P-42)

**Pase**
- Se firma `v1.<evento>.<invitado>` con la llave Ed25519 del tenant. El QR lleva el token completo y la base guarda solo `qr_code_hash` = SHA-256 del token.
- El token es **determinista**: Ed25519 da la misma firma para el mismo mensaje. Reenviar el pase da el mismo QR y el mismo hash, y volver a confirmar después de declinar también (Q2).
- Si el anfitrión cambia la mesa después de confirmado, el pase no se reenvía solo. El QR no lleva la mesa y la puerta muestra la de la lista (Q10, aprobada).
- La llave del pase no rota en el Sprint 11 (Q15, aprobada).
- `verify` solo necesita la llave pública: revisa el formato, la firma y que el evento sea el del escáner. Lo pide el criterio "uno alterado o de otro evento se rechaza", con prueba unitaria y sin red.
- **Un pase es válido solo si:** la firma es buena, **y** el hash está en la lista de confirmados del evento que el escáner bajó, **y** el evento no está cancelado. La sección 8 muestra por qué la firma sola no basta. La lista es la que P-41 ya dice que el escáner descarga. Su formato se fija en la Fase 4 (D01 a D03).
- La imagen del pase lleva nombre, mesa, platillo y QR (C03). Con Q5 dice cuántas personas cubre y su reparto: "Familia López · 4 pases · Res ×3, Vegano ×1". Sale con un mensaje de ubicación tomado de `locations.geo_coordinates` (Op §3.3, "mapa GPS de llegada") y con el texto de alergias (decisión de MrM del 14/11/2026). La plantilla `invitacion_evento` manda `party_size` en "pases asignados" (C02).

**Un QR para N personas en la puerta (Q5; el escáner es de la Fase 4)**
- **El token no cambia: N no va en el QR.** Va en la lista del evento que el escáner baja: `{qr_code_hash, nombre, party_size, mesa, menu_counts}`. Así, si el anfitrión cambia los pases, el QR que ya tiene la familia sigue sirviendo, y R2 se mantiene: un solo pase por fila.
- **Al escanear**, el escáner muestra "Familia López · 4 pases · ya entraron 1 · mesa 8". Cada persona que entra suma 1, y con N entradas el pase deja de dejar pasar a más (`EntradasMaxN`).
- **Límite que encontró el modelo:** con **dos escáneres sin red** al mismo tiempo, cada uno solo ve sus propias entradas, y una fila de N puede entrar hasta 2N veces (sección 8.3). Sin red no hay forma de evitarlo del todo. Queda como Q19 para la Fase 4, con propuestas. En el Sprint 11 no cambia nada: el formato de la lista es lo único que se fija.

**Cancelación (11b)**, en una transacción con `SELECT … FOR UPDATE` sobre el evento:
1. Solo desde CONFIRMED y antes de la fecha del evento (Q12).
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
    s1 --> s3: Toca No podré asistir [cambia su respuesta]
    s4 --> s1: Llega el pase
    s4 --> s2: El ADMIN cancela / El coordinador cierra
    s4 --> s3: Toca No podré asistir [cambia su respuesta]
    s5 --> s4: Elige platillo
    s5 --> s2: El ADMIN cancela / El coordinador cierra
    s5 --> s3: Toca No podré asistir
    s6 --> s2: El ADMIN cancela / El coordinador cierra
    s6 --> s7: Llega la invitación
    s7 --> s5: Toca Confirmar
    s7 --> s2: El ADMIN cancela / El coordinador cierra
    s7 --> s3: Toca No podré asistir
    s3 --> s1: Elige platillo [cambia su respuesta]
    s3 --> s4: Elige platillo [cambia su respuesta]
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
    s1 --> s0: El ADMIN cancela
    s2 --> s0: El ADMIN cancela
    s3 --> s1: El escáner 1 deja pasar a una persona
    s3 --> s2: El escáner 1 deja pasar a una persona
    s3 --> s0: El ADMIN cancela / Toca No podré asistir [cambia su respuesta]
    s0 --> s3: Elige platillo [cambia su respuesta] / Llega el pase
```

El diagrama de la puerta muestra Q20. Antes de que entre alguien, un "No podré asistir" o una cancelación invalidan el pase, y un nuevo platillo lo vuelve a validar (Q2). **Después de la primera entrada, solo la cancelación lo invalida**: la respuesta está congelada y el pase sigue sirviendo para el resto de la fila.

El diagrama no dibuja "El anfitrión cambia los pases", porque solo pasa antes de que entre alguien. En el del invitado tampoco aparece "Cambia el platillo de una persona": no cambia el estado que ve el lector y se queda dentro de "Confirmado con pase".

El diagrama del invitado no dibuja varias cosas, porque no cambian el estado que ve el lector:
- los reintentos del proveedor ("Meta rechaza el envío");
- "Pasa la fecha límite";
- los toques que el core-api no acepta.

Las flechas "[cambia su respuesta]" (Q2) solo existen con el evento CONFIRMED, antes de la fecha límite (Q3) y antes de la primera entrada (Q20). Después, ese mismo toque se queda en su estado y se anota para B01.

### 8.2 Reglas y cómo las cumple el diseño

| # | Regla | Cómo se cumple |
|---|---|---|
| R1 | **Sin CONFIRMED no hay pase** (`SinPaseSinConfirmar`) | (a) Solo `apply_tap(PickDish)` pone CONFIRMED y llena `qr_code_hash`, en la misma transacción. DECLINED lo vuelve NULL. (b) `authorize-send` con `purpose = PASS` pide `rsvp_status = CONFIRMED` **y** que `qr_code_hash` sea el del pase que se va a mandar, bajo `FOR SHARE` del invitado. (c) En la puerta, el pase vale solo si su hash está en la lista de confirmados |
| R2 | **Una fila tiene a lo más un pase válido**, aunque cubra N personas (`UnSoloPaseValido`) | `UNIQUE(invitations.guest_id)` + un solo `qr_code_hash` por invitación + token determinista. Aunque el invitado toque dos veces, el token es el mismo. N vive en la lista, no en el token, así que cambiar los pases no da otro QR |
| R2b | **Volver a confirmar da el mismo pase**: mismo token, mismo hash; nunca existe un segundo pase (`MismoPaseAlReconfirmar`, **Q2**) | El token es `sign(evento, invitado)` sin número aleatorio, así que confirmar, declinar y volver a confirmar escriben el mismo `qr_code_hash`. La regla cuenta todo pase que existe: en el teléfono, en la base o en camino |
| R3 | **Un evento CANCELLED no manda invitaciones ni pases** (`CanceladoNoEnvia`) | `authorize-send` (GUESTS) toma `FOR SHARE` sobre el evento y exige `accepts_guest_messages(event)`. `cancel` toma `FOR UPDATE`. Toda autorización queda antes o después de la cancelación, nunca en medio. Lo que llega después sale SKIPPED, sin reintento. `apply_tap` también se niega con `EVENT_NOT_OPEN` |
| R3b | **Todo invitado que recibió la invitación recibe el aviso** si el ADMIN eligió avisar (`AvisoATodoInvitado`) | `sent_at` se escribe **al autorizar**, bajo el mismo candado, no al llegar la respuesta del proveedor. Si el envío termina DEAD, se borra |
| R4 | **Reembolso 80/50/0 % por días** (`Reembolso80_50_0`) | Los días se cuentan con `clock.tenant_today` (DEC 05/11/2026), nunca con `date.today()`. El porcentaje sale de `pricing.refund_percentage` con `cancellation_policy_json` |
| R4b | **Un evento cancelado no manda encuesta** (`CanceladoSinEncuesta`) | La encuesta solo sale de CLOSED, y CLOSED y CANCELLED se excluyen |
| R5 | **RSVP en 2 toques como máximo**, también con N personas (`RsvpEnDosToques`) | Toque 1: [Confirmar asistencia] en la plantilla. Toque 2: el **botón** del platillo, que vale para toda la fila, y con él sale el pase. El reparto por persona y las alergias son opcionales, después del pase. Los platillos van como **botones de respuesta**, hasta 3 por mensaje, y no como lista (Q4, decidido). El modelo lo prueba con N = 2 |
| R6 | **Un platillo por persona** (`UnPlatilloPorPersona`, Q5): con CONFIRMED, `sum(menu_counts) = party_size`; si no, `menu_counts` está vacío. Es lo que hace que B01 cuadre | (a) PickDish pone a los N en un platillo. (b) MovePerson **mueve** a una persona: resta del platillo del grupo y suma al otro, nunca suma sola. (c) Decline vacía `menu_counts`. (d) El PATCH de B03 rechaza un reparto que no suma los pases (`MENU_COUNTS_MISMATCH`). En la base se agrega `CHECK` de que `menu_counts` sea un objeto; la suma la revisa `guest_flow`, porque un CHECK no suma un JSON |
| R7 | **Un pase de N deja entrar a N como máximo** (`EntradasMaxN`, Q5) | La lista del escáner trae `party_size`, y cada entrada suma 1 contra ese tope. Se cumple con **un** escáner, o con varios mientras tengan red. Con varios **sin red**, no (sección 8.3 y Q19) |
| R8 | **Después de la fecha límite, ningún toque cambia la respuesta** (`SinCambiosTrasFechaLimite`, **Q3**) | `apply_tap` compara `today` (`clock.tenant_today`) con `rsvp_deadline` antes de cualquier cambio y devuelve `RSVP_CLOSED` con el texto de MrM. Vale para los cuatro toques: Confirmar, No podré asistir, platillo y reparto |
| R8b | **Cada intento después de la fecha límite queda anotado y B01 lo muestra** (`IntentoTardioRegistrado`, **Q3**) | Con `RSVP_CLOSED`, `RsvpOutcome.late_tap` lleva qué tocó. El router lo guarda en `guests.late_rsvp_at` y `late_rsvp_tap` en la misma transacción, y `rsvp-summary` lo lista |
| R9 | **Después de la primera entrada, la respuesta no cambia** (`CongeladaTrasEntrar`, **Q20**) | `apply_tap(..., checked_in)` devuelve `ALREADY_CHECKED_IN` a Decline, PickDish y MovePerson; el PATCH de B03 ya no deja cambiar los pases. Reenviar el pase sí se puede: no cambia nada |
| R9b | **El pase sigue sirviendo para el resto de la fila** mientras el evento no esté cancelado (`PaseSirveAlResto`, **Q20**) | Sale de R9: el hash y el CONFIRMED no cambian, así que el pase sigue en la lista |

### 8.3 Caminos que rompían una regla y cómo se corrigieron

TLC corrió el diseño sin las guardas (v0) y después con ellas (v1). También corrió el diseño final sin cada guarda, una a la vez. Cada guarda que se quita rompe solo su regla. Los caminos son los más cortos que encontró TLC (`docs/sprint11/reporte_tlc.txt`) y coinciden con los del gemelo en Python (`reporte_modelo.txt`).

| Regla | Camino (v0 o variante) | Corrección en el diseño |
|---|---|---|
| R1 | Enviar → sale → llega → Confirmar → elige platillo → **No podré asistir**. El hash del pase se queda con DECLINED | DECLINED borra `qr_code_hash` en la misma transacción (`GUARDA_RSVP`) |
| R1 | (escáner que solo revisa la firma) … elige platillo → **sale el pase → No podré asistir → llega el pase**. El invitado trae un pase con firma buena y ya no está confirmado | La validez en la puerta = firma **y** hash en la lista de confirmados **y** evento no cancelado. La firma sola no basta porque el token es determinista y no se puede revocar |
| R2 | (escáner que solo revisa la firma y token con número aleatorio) Confirmar → platillo → llega el pase → **platillo otra vez** → llega otro pase. Hay dos pases válidos | El token determinista de P-41, sin número aleatorio, más la lista: solo vale el hash actual |
| R2b (Q2) | (token con número aleatorio, aunque el escáner revise la lista) Confirmar → platillo → sale el pase → llega el pase → **platillo otra vez**. Se crea un segundo token y el teléfono tiene un pase que ya no sirve | El token determinista: `sign(evento, invitado)`. Volver a confirmar da el mismo pase |
| R3 | Enviar → **el ADMIN cancela** → sale la invitación. El trabajo ya estaba en la cola del broker | `authorize-send` revisa el estado del evento bajo candado en cada mensaje, no solo al encolar (`GUARDA_EVENTO`) |
| R3b | Enviar → sale la invitación → **el ADMIN cancela** → llega la invitación. Al cancelar, `sent_at` seguía vacío, así que ese invitado no recibe el aviso | `sent_at` se escribe al autorizar (`SENT_AT_AL_AUTORIZAR`) |
| R4 | El ADMIN cancela **a 91 días, después de las 18:00** con `date.today()` en UTC: cuenta 90 días y da 50 % en vez de 80 % | Contar con `clock.tenant_today` (`DIA_DEL_SALON`) |
| R5 | (platillos en **lista** interactiva) Confirmar → **abre la lista** → elige → llega el pase: **3 toques**. También rompe el "< 3 clics" del Operativo §4 | Platillos como botones de respuesta. Con 4 opciones (Op §2.4: Carne, Pescado, Vegano, Infantil) se mandan 2 mensajes (3 + 1) y siguen siendo 2 toques (Q4) |
| R6 (Q5) | Confirmar → platillo → **No podré asistir**. `menu_counts` se queda con 2 platillos de una fila que ya no viene, y B01 los sigue contando | Decline vacía `menu_counts` (`BORRA_PLATILLOS_AL_DECLINAR`) |
| R6 (Q5) | Confirmar → platillo → **"cambia el platillo de una persona"** leído como "+1 Vegano": hay 3 platillos para 2 personas | El toque mueve a una persona; no suma (`CAMBIO_MUEVE_UNO`) |
| R6 (Q5) | Confirmar → platillo → **el anfitrión cambia los pases** de 2 a 1 y el reparto se queda en 2 | El PATCH de los pases pide el reparto nuevo y valida la suma (`REPARTE_AL_CAMBIAR_PASES`) |
| R7 (Q5) | (dos escáneres sin red) … el anfitrión baja la fila a 1 pase → llega el pase → **el escáner 1 deja pasar a una persona → el escáner 2 deja pasar a otra**: entran 2 con un pase de 1 | **No se corrige en el Sprint 11; es de la Fase 4.** Sin red, dos escáneres no pueden saber uno del otro. Propuestas en Q19 |
| R8 y R8b (Q3) | (sin la guarda de fecha límite) Enviar → sale → llega → **pasa la fecha límite → No podré asistir**: la respuesta cambia tarde. Con **Confirmar** en vez de No, se muestra el platillo y nadie anota el intento | `apply_tap` rechaza con `RSVP_CLOSED` todo toque después de la fecha límite (`FECHA_LIMITE`) |
| R8b (Q3) | (con la guarda, pero sin anotar) … pasa la fecha límite → **Toca Confirmar [no se acepta]**. El invitado recibe el texto, pero B01 nunca se entera | El router guarda `late_rsvp_at` y `late_rsvp_tap` con el rechazo (`REGISTRA_INTENTO_TARDIO`) |
| R9 y R9b (Q20) | (sin congelar) Confirmar → platillo → sale → llega el pase → **el escáner deja pasar a una persona → No podré asistir**: el pase deja de servir y el resto de la fila se queda afuera. Con **otro platillo** en vez de No, cambia el reparto de alguien que ya entró | `apply_tap` rechaza con `ALREADY_CHECKED_IN` después de la primera entrada (`CONGELA_AL_ENTRAR`) |

**Resultado con TLC (medido, 21/11/2026).** Con todas las guardas (v1) y un escáner, **TLC encontró las 14 reglas y `NoDeadlock` cumplidas en 15,690 estados distintos.** Cada guarda que se quita rompe su regla, con los caminos de la tabla:

| Corrida | Estados (TLC = Python) | Reglas que rompe |
|---|---|---|
| v1 token aleatorio | 37,362 | R2b |
| v1 sin `FECHA_LIMITE` | 20,146 | R8, R8b |
| v1 sin `REGISTRA_INTENTO_TARDIO` | 15,690 | R8b |
| v1 sin `CONGELA_AL_ENTRAR` | 26,220 | R9, R9b |
| v1 sin `CAMBIO_MUEVE_UNO` | 18,954 | R6 |
| v1 sin `REPARTE_AL_CAMBIAR_PASES` | 27,798 | R6 |
| v1 con escáner que solo revisa la firma | 17,328 | R1 |
| v1 con escáner de firma y token aleatorio | 51,759 | R1, R2, R2b |
| v1 con dos escáneres sin red | 32,538 | R7 |
| v1 con invitado directo y platillos en lista | 1,528 | R5 |

- **Gemelo.** En cada corrida, el gemelo en Python cuenta los mismos estados que TLC. Eso prueba que los dos modelos son el mismo.
- **v0.** v0 rompe nueve reglas con los caminos de la tabla. El gemelo exploró sus 469,592 estados.
- **Cinco reglas sin revisar en v0:** R2, R2b, R4b, R5 y R7. Después del primer camino roto, el skill para cada corrida de TLC en 100,000 estados, así que esas cinco quedaron sin revisar en v0. Las mismas cinco se revisan en las corridas de una guarda.

### 8.4 Lo que el modelo deja fuera
- **Una sola fila y un solo evento.** La fila cubre 1 o 2 personas, que pueden elegir entre 2 platillos. La concurrencia entre filas no cambia ninguna regla, porque cada fila tiene su candado.
- **La puerta, simplificada:** cada escaneo deja pasar a una persona, y "sincronizar" junta de golpe las entradas de todos los escáneres.
- **Días como valores sueltos** (100, 91, 90, 60, 30, 29, 10 y 0), cada uno a mediodía o después de las 18:00. No modela el paso del tiempo.
- **La fecha límite como un solo paso** ("pasa la fecha límite") que puede llegar en cualquier momento mientras el evento está CONFIRMED, también antes de una entrada. No modela que el día del evento llega después de la fecha límite.
- **Los textos del bot.** El modelo dice cuándo se rechaza un toque, no qué texto sale.
- **El clasificador de Q8.** Es texto libre después del pase y no cambia el estado de la fila; se prueba con su suite (§8.6).
- **El escáner de la Fase 4 solo como regla de validez.** No modela cuándo baja la lista: si baja antes de una cancelación o de un "No podré asistir", la puerta sin red no se entera (Q11).
- **La encuesta por dentro** (Q13).
- **Un pase que ya llegó no se puede borrar del teléfono.** Por eso la validez vive en la lista y no en el mensaje.

### 8.5 Cómo se vuelve a generar
- **TLC (lo que revisa las reglas).** `cd docs/sprint11 && TLA2TOOLS=<ruta>/tla2tools.jar STATECHART=<pstack>/skills/statechart/scripts/statechart.ts sh correr_tlc.sh <carpeta nueva fuera del repo> > reporte_tlc.txt`.
  - Corre las 13 variantes con el skill statechart, cada una con un worker de TLC, en unos 70 s (medido en esta PC).
  - `Sprint11.cfg` es el diseño final; la cfg de cada variante se genera en la carpeta de salida.
  - Para una sola corrida a mano: `java -XX:+UseParallelGC -cp tla2tools.jar tlc2.TLC -workers 2 -config Sprint11.cfg Sprint11.tla`, en 2 s.
- **Cómo se instaló TLC (21/11/2026).** mise no estaba instalado y Java ya estaba: Temurin 17.0.7 en `C:\Program Files\Eclipse Adoptium`.
  - Se bajó solo `tla2tools.jar` 1.7.4 de los releases de `tlaplus/tlaplus` en GitHub, a `C:\Users\MrM\.local\share\tlaplus\1.7.4\`, fuera del repo.
  - Su SHA-256 es el mismo que fija el skill: `936a2620…50e88`.
  - El skill acepta `TLA2TOOLS` y `JAVA` en lugar de mise.
- **Python (lo que dibuja los diagramas).** `cd docs/sprint11 && python -I modelo_s11.py . > reporte_modelo.txt`.
  - Corre las mismas variantes en unos 2 min y escribe `flujo_invitado.mmd`, `flujo_evento.mmd` y `flujo_puerta.mmd`.
  - El skill no dibuja el diseño final: pasa de su tope de 500 estados para un diagrama, y solo dibuja los caminos rotos. Las vistas `vista_*.mjs` dan las palabras de esos caminos.
- Cuando exista el código, cada camino de la tabla 8.3 se vuelve una prueba que lo recorre paso por paso contra el core-api (skill statechart, "replay").

### 8.6 Pruebas que salen de aquí (criterios del Sprint 11)
- `apply_tap`: una tabla que recorre cada estado con cada toque, junto con los caminos de 8.3.
  - Q2: confirmar, declinar y volver a confirmar dan el mismo `qr_code_hash`.
  - Q3: un día después de `rsvp_deadline`, los cuatro toques devuelven `RSVP_CLOSED` sin cambiar la fila y con `late_tap`. El mismo día de la fecha límite, el toque se acepta.
  - Q20: con `checked_in`, Decline, PickDish y MovePerson devuelven `ALREADY_CHECKED_IN`, y Confirmar reenvía el pase.
- El router de RSVP guarda `late_rsvp_at` y `late_rsvp_tap`, y `rsvp-summary` los devuelve.
- `passes`: firmar y verificar solo con la llave pública y sin red; un pase alterado, uno de otro evento y uno con firma de otro tenant se rechazan.
- Concurrencia: cancelar mientras sale una invitación da SKIPPED o aviso, nunca una invitación sin aviso. Es el mismo patrón que `test_enlace_del_anfitrion_dos_usos_*`.
- Playwright cuenta 2 toques en el simulador, con una fila de 1 pase y con una de 4. El simulador dibuja los platillos como botones, igual que Meta.
- Q5: después de cualquier secuencia de PickDish, MovePerson, Decline y PATCH, `sum(menu_counts) == party_size` con CONFIRMED y `menu_counts == {}` sin CONFIRMED. B01 suma personas, y la importación lee la columna "pases".
- **Q8 · suite de 20 frases de `guest_notes.classify`** contra el modelo local, con la clase esperada. ⚠ marca las trampas:

  | Clase | Frases |
  |---|---|
  | ALLERGY (6) | "soy alérgico a los mariscos" ⚠ (MrM) · "mi hija es alérgica al cacahuate" · "alergia a la nuez" · "no como gluten, soy celíaca" · "mi esposo no puede comer lácteos" · "tengo alergia al camarón" |
  | HIGH_CHAIR (4) | "necesitamos una periquera" · "vamos con un bebé, apártennos una silla alta" · "llevo a mi bebé de 8 meses, necesito silla para bebé" · "una silla para bebé, por favor" |
  | QUESTION (6) | "¿tienen opción sin nueces?" ⚠ (MrM) · "¿el platillo vegano lleva gluten?" ⚠ · "¿puedo llevar a mi bebé?" ⚠ · "¿dónde me estaciono?" · "¿a qué hora empieza?" · "¿cuál es el código de vestimenta?" |
  | OTHER (4) | "gracias" · "ahí nos vemos" · "muchas felicidades a los novios" · "ok" |

  - La suite pasa si las 20 salen bien con `source = LLM`.
  - Aparte, se prueba el respaldo: con el modelo apagado, `classify` contesta con `source = KEYWORDS` y nunca lanza.
  - Cada ALLERGY y HIGH_CHAIR guardado contesta "Anoté: …" con lo que quedó en la base.
  - En E2E corre con `FakeLLM`; la suite con el modelo real corre aparte, como la de calidad del bot del Sprint 9.
- El bot comercial nunca recupera un fragmento EVENTO.

---

## 9. Pendientes para MrM (los documentos no lo dicen)

**Resueltas por MrM el 21/11/2026** (`docs/DECISIONES.md`, "Decisiones de MrM para el Sprint 11"). Se quedan aquí para que el diseño se lea completo.

| # | Pregunta | Respuesta de MrM y dónde cambia el diseño |
|---|---|---|
| ~~Q1~~ ✅ | Nombres de `events.status` | "Los estados del evento son CONFIRMED, CLOSED y CANCELLED." `EventStatus` (§3), migración 0026 (§5.2) |
| ~~Q2~~ ✅ | ¿El invitado puede **cambiar su respuesta** con los botones viejos? | "El invitado puede cambiar su respuesta mientras el evento esté CONFIRMED y antes de la fecha límite. Si vuelve a confirmar, recibe el mismo pase." §3, §5.1 (`confirmed_at`, mismo hash), §7, reglas R2b y R8 (§8) |
| ~~Q3~~ ✅ | ¿Qué pasa con un toque **después de la fecha límite**? | "Después de la fecha límite, el toque se rechaza con 'La fecha para confirmar ya pasó. Escríbele a los anfitriones.' y B01 muestra el intento." `RSVP_CLOSED` y `LateTap` (§3), `guests.late_rsvp_at` y `late_rsvp_tap` (§5.1), B01 (§6.5), reglas R8 y R8b |
| ~~Q4~~ ✅ | Platillos: botones o lista | Botones, hasta 3 por mensaje, con etiqueta de 20 caracteres como máximo. Falta confirmar en un teléfono real que la lista pide el toque extra |
| ~~Q5~~ ✅ | Varios pases por fila | Una fila cubre N personas, con un solo pase QR y un platillo por persona. `party_size` y `menu_counts` (§5.1), toque 2 para toda la fila (§3), B01 cuenta personas (§6.5), la puerta usa N de la lista (§7), reglas R6 y R7 |
| ~~Q6~~ ✅ | Importar .xlsx | Todo o nada. Y "aprobadas tal como están propuestas": volver a subir solo agrega (un teléfono repetido es error); sin plantilla para descargar, sin alta manual y sin borrado de invitados hasta que MrM lo pida |
| ~~Q7~~ ✅ | Lote que pasa el cupo | Se rechaza completo y se ve cuántas invitaciones faltan para el cupo (§6.1) |
| ~~Q8~~ ✅ | **Texto libre después del pase:** ¿alergia o duda? | "El modelo de lenguaje clasifica el texto libre que llega después del pase, con salida estructurada (ALLERGY, HIGH_CHAIR, QUESTION u OTHER). Las palabras clave solo son respaldo si el modelo no contesta. El bot siempre responde lo que guardó ('Anoté: alergia a nueces'). La suite tiene 20 frases, con trampas como '¿tienen opción sin nueces?' (pregunta) y 'soy alérgico a los mariscos' (alergia)." `guest_notes.py` y `llm.py` en el broker (§3, §4), `/guests/notes` (§6.2), suite (§8.6) |
| ~~Q9~~ ✅ | Un teléfono que es lead e invitado, o invitado de dos eventos | Aprobada como estaba propuesta. Los toques `rsvp:*` siempre van al flujo del invitado. El texto libre va al bot de invitados si el número es invitado de un evento CONFIRMED que todavía no pasa; si son varios, el más próximo. Si no, va al bot comercial |
| ~~Q10~~ ✅ | ¿El pase se reenvía si cambia la mesa? | Aprobada como estaba propuesta. No se reenvía solo; el QR no lleva la mesa y la puerta muestra la de la lista (§7) |
| ~~Q11~~ ✅ | Fase 4: cuándo baja el escáner la lista | Aprobada como estaba propuesta. Fuera del Sprint 11; la validez es firma + lista + evento no cancelado |
| ~~Q12~~ ✅ | Después de cancelar | Aprobada como estaba propuesta, con su texto. A04 y A01 no lo cuentan como fecha ocupada y A04 lo muestra tachado. El HOST sigue entrando, en solo lectura. El bot contesta "Este evento fue cancelado; si tienes dudas, escribe al salón". Solo se cancela antes de la fecha (§5.2, §6.1, §7) |
| ~~Q13~~ ✅ | Encuesta | Aprobada como estaba propuesta. Sale a las 10:00 de la zona del salón; el formato de las respuestas se decide en el 11b |
| ~~Q14~~ ✅ | A10: asistencia y cargo final | Aprobada como estaba propuesta. La asistencia se captura a mano en la Fase 3. El cargo final no entra: el Op §2.6 dice "contabiliza" |
| ~~Q15~~ ✅ | Rotación de la llave del pase | Aprobada como estaba propuesta. Sin rotación en el Sprint 11 (§7) |
| ~~Q16~~ ✅ | P-45: ¿en qué sprint? | "El borrado de los 90 días (P-45) se hace al cierre del Sprint 11b." Sobre los eventos CLOSED y CANCELLED (§1) |
| ~~Q17~~ ✅ | ¿Confirmar a menos personas desde WhatsApp? | "No entra en el Sprint 11. Desde WhatsApp se confirma la fila completa. Para bajar el número de pases, el anfitrión lo cambia en B03." |
| ~~Q20~~ ✅ | ¿Se congela la respuesta cuando alguien de la fila ya entró? | "Después de la primera entrada de una fila, su respuesta ya no cambia y el pase sigue sirviendo para el resto." `ALREADY_CHECKED_IN` (§3, §4), reglas R9 y R9b; la puerta en §8.1 |
| ~~Q22~~ ✅ | Reparto por persona con botones opcionales | "Se aprueba. Después del pase llega un mensaje opcional con botones; cada toque mueve a una persona a ese platillo ('Anotado: 3 Res, 1 Vegano'). El anfitrión también puede corregir el reparto en B03." (§3, regla R6) |

**Siguen abiertas**

| # | Pregunta | Propuesta mientras tanto |
|---|---|---|
| **Q18** | ¿Cuántos pases puede tener una fila como máximo? | 20 (`CHECK`). Con más, el reparto por persona pide demasiados toques |
| **Q19** *(Fase 4)* | **Dos escáneres sin red** pueden dejar entrar 2N con un pase de N (camino en §8.3). ¿Cómo se opera la puerta? | (a) Un solo escáner por evento cuando no hay red; (b) con varios, sincronizar en cuanto haya red y avisar en D03 y al anfitrión si una fila pasó de N; (c) repartir los N entre escáneres (no se recomienda: una familia no llega por una sola puerta). Propuesta: (a) + (b) |
| **Q21** | Alergias y silla para bebé son de la **fila** (P-44). ¿Hace falta saber **cuántas** sillas para bebé por fila? | Se queda como sí/no y el número va en el texto de alergias. Si se pide el número, `needs_high_chair` pasaría a entero, lo que cambia P-44 |
| **Q23** | Al importar, ¿se avisa si la suma de pases pasa el aforo contratado (`events.max_capacity` + tolerancia, Op §3.1)? | Se avisa en B03 y no se bloquea, como el aviso de duplicados de leads |
| **Q24** *(nueva, Q3)* | Un invitado **ya confirmado** toca Confirmar después de la fecha límite, por ejemplo porque borró el pase. ¿Se le rechaza o se le reenvía su pase? Reenviar no cambia nada | El diseño y el modelo siguen la letra de Q3: se rechaza y se anota, y B01 lo muestra. Propuesta: reenviarle el pase, porque es el mismo y no cambia la respuesta (R2b) |
| **Q25** *(nueva, Q3)* | Después de la fecha límite el bot dice "Escríbele a los anfitriones", pero hoy nadie puede cambiar la respuesta: el PATCH de B03 no toca `rsvp_status`. ¿El anfitrión (o el ADMIN) puede confirmar o declinar una fila desde B03 después de la fecha límite? | Sí: un botón en B03 que llama a la misma `apply_tap` como el anfitrión, sin la regla de la fecha límite. Así se emite o se borra el pase igual que con el toque y se cumplen R1, R2b y R6. Sin esto, un invitado tardío no tiene forma de quedar confirmado |
| **Q26** *(nueva, Q20)* | Con Q20, ¿también se congela el **reparto de platillos** (el toque opcional de Q22 y el PATCH de B03) después de la primera entrada? | Sí, en el diseño y en el modelo: "su respuesta ya no cambia" incluye los platillos, porque la cocina ya sirve con ese reparto. Si MrM quiere permitirlo, solo cambia `apply_tap(MovePerson)` |
| **Q27** *(nueva, Q8)* | ¿Qué contesta el bot a un texto OTHER ("gracias", "ahí nos vemos"), donde no se guarda nada? | "¡Gracias! Si tienes una duda del evento, escríbela aquí." (texto por aprobar). Para cumplir "siempre responde lo que guardó", nunca dice "Anoté" si no guardó nada |

---

## 10. Lo que este diseño no cambia
- Las tablas y los atributos del SRS §4 (GUESTS, INVITATIONS, EVENTS, BUSINESS_RULES) se conservan con sus nombres. Solo se agregan columnas, y `qr_code_hash` acepta NULL mientras no hay pase.
- El webhook del SRS §5 sigue en el broker (P-38).
- El motor de reglas no cambia: la cancelación usa `pricing.refund_percentage` tal como está.
