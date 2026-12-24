# Diseño del Sprint 11b · Cierre del evento (A10), encuesta (C05), cancelación (P-42) y retención (P-45)

> **Estado: aprobado por MrM (22/11/2026) e implementado el 22/12/2026.** La migración quedó como `0027` (este texto dice `0026`). Lo que cambió al programarlo está en `docs/DECISIONES.md`, "Implementación del Sprint 11b".
> Base: Definición Operativa v1.0 (§2.6, §3.1, §4), SRS v5.0 (§4 EVENTS, GUESTS, INVITATIONS, BUSINESS_RULES), `docs/PLAN_FASE3.md` (§4 C05, §7, §8 A10, §10 Sprint 11, §11, §12 P-42, P-45, P-46) y `docs/DECISIONES.md` (Q1, Q12, Q13, Q14, Q16 y "Decisiones de MrM antes del Sprint 11b").
> Parte de `docs/SPRINT11_DISENO.md`, que ya bosquejaba el 11b (§1, §5.2, §6.1, §7). **Este documento reemplaza esas partes del 11b**; los cambios están marcados con ⚠ en la sección 9.
> Lo que los documentos no dicen está en la **sección 10 como pendiente**. El modelo, el prototipo de C05 y los reportes están en `docs/sprint11/`.

**Objetivo.** Dejar fijos los tipos, los módulos, los endpoints, la migración `0026` y lo que toca en el código para:
- A10: cerrar el evento con la asistencia capturada a mano (Q14);
- C05: la encuesta (Q13);
- P-42: cancelar con reembolso;
- P-45: borrar los datos de los invitados 90 días después, solo de eventos CLOSED y CANCELLED (Q16).

El ciclo de vida del evento se revisó con TLC contra 12 reglas.

---

## 1. Criterios de aceptación que entran (PLAN_FASE3 §10, Sprint 11)

- [ ] Cancelar a 100, 60 y 10 días da 80 %, 50 % y 0 % sobre lo pagado, libera la fecha y avisa al anfitrión.
- [ ] La encuesta sale al día siguiente del cierre y sus respuestas se ven en A10.
- [ ] (Q16) El borrado de los 90 días corre sobre los eventos CLOSED y CANCELLED, y nunca sobre uno vigente.

## 2. Tres formas que se compararon (skill architect)

| Decisión | Forma descartada | **Forma elegida** | Por qué |
|---|---|---|---|
| Quién decide qué mensaje sale con cada estado del evento | Cada flujo revisa el estado a su manera. Hoy: `accepts_guest_messages` = CONFIRMED, más una excepción para `CANCEL_NOTICE` en `authorize_guest_message` | **Una tabla** `guest_flow.ALLOWED[status] → propósitos`, que lee `authorize-send` bajo `FOR SHARE` del evento | La función de hoy bloquearía la encuesta de un CLOSED y el texto de Q12 a un invitado de un CANCELLED (§6.3, caminos de `v1_guarda_actual`). Con la tabla, cada propósito tiene una sola regla |
| Quién guarda en qué pregunta va la encuesta | El broker recuerda el paso ("esperando banquete") | **La fila `survey_responses`**, con cada botón cargando su dato: `enc:<survey_id>:<pregunta>:<valor>` | Es la forma B del Sprint 11 (§2 de SPRINT11_DISENO): un solo dueño del estado, toques idempotentes, y el broker no sabe de encuestas |
| Quién borra en P-45 | El core-api borra todo en una transacción, incluidas las tablas `whatsapp.*` | **El core-api decide y el broker borra**, en tres fases idempotentes (§4.4) | PLAN_FASE3 §1: "el broker es dueño de la conversación". El broker borra con el mismo candado que usa su worker, y una caída a media limpieza se repite sin daño |

---

## 3. Tipos (forma de los datos)

Bosquejos en Python. Los nombres del SRS §4 van tal cual.

```python
# core-api/app/models.py
class EventStatus(str, enum.Enum):      # Q1 (MrM 21/11/2026) · P-42 · Op §2.6
    CONFIRMED = "CONFIRMED"; CLOSED = "CLOSED"; CANCELLED = "CANCELLED"

class PaymentKind(...): REFUND = "REFUND"  # P-42 · se suma a DEPOSIT/SECOND/FINAL

# core-api/app/guest_flow.py · reemplaza accepts_guest_messages (se migran sus 4 llamadas y se borra)
Purpose = Literal["INVITATION", "DISHES", "PASS", "ANSWER", "CANCEL_NOTICE", "SURVEY"]
ALLOWED: Mapping[EventStatus, frozenset[Purpose]] = {
    EventStatus.CONFIRMED: {"INVITATION", "DISHES", "PASS", "ANSWER"},
    EventStatus.CLOSED:    {"SURVEY", "ANSWER"},          # la encuesta y las respuestas a sus toques
    EventStatus.CANCELLED: {"CANCEL_NOTICE", "ANSWER"},   # el aviso y el texto de Q12
}
def allows(status: EventStatus, purpose: Purpose) -> bool: ...

# core-api/app/event_lifecycle.py
@dataclass(frozen=True)
class CancellationQuote:                 # lo que A10 muestra antes de confirmar (ya en SPRINT11_DISENO §3)
    days_before: int                     # event_date − clock.tenant_today(tenant); ≥ 1 para poder cancelar
    refund_percentage: Decimal           # pricing.refund_percentage(cancellation_policy_json, days_before)
    paid_total: Decimal                  # payments.paid_total: DEPOSIT + SECOND + FINAL, sin REFUND
    refund_amount: Decimal               # money(paid_total × % / 100)

class ExtraLineIn(BaseModel):            # Op §2.6 "horas extra o consumos adicionales" · Q32
    catalog_item_id: UUID
    quantity: condecimal(gt=0, max_digits=10, decimal_places=2)

class ClosureIn(BaseModel):              # POST /events/{id}/close
    attendance: conint(ge=0, le=100_000) # Q14: asistentes reales, capturados a mano en la Fase 3
    extras: conlist(ExtraLineIn, max_length=50) = []

@dataclass(frozen=True)
class Closure:                           # lo que se guarda en events.closure_json; A10 lo muestra (pura)
    attendance: int
    contracted: int | None               # events.max_capacity (= quotations.guest_count)
    tolerance_guests: int                # quotations.breakdown_json.tolerance.guests (ROUND_DOWN, Op §3.1)
    excess_guests: int                   # max(0, attendance − (contracted + tolerance_guests))
    extra_guest_price: Decimal           # breakdown_json.tolerance.extra_guest_price
    lines: tuple[ClosureLine, ...]       # la del excedente + los extras, con copia del insumo (como QUOTATION_ITEMS)
    subtotal: Decimal; tax_percentage: Decimal; tax: Decimal; total: Decimal
    confirmed_persons: int               # referencia: personas CONFIRMED de B01 al cerrar

def closure(breakdown: dict, contracted: int | None, attendance: int, extras: list[ClosureLine],
            confirmed_persons: int) -> Closure: ...           # pura: la prueban tablas, sin base
def survey_due_at(closed_at: datetime, event_date: date, zone: ZoneInfo) -> datetime: ...   # §5.3, pura

# core-api/app/survey_flow.py · pura, sin I/O (bosquejo corrido: docs/sprint11/c05/encuesta_c05.mjs, `apply`)
Question = Literal["salon", "banquet", "service"]       # las columnas de survey_responses
@dataclass(frozen=True)
class SurveyTap:                          # parseado en la frontera: enc:<survey_id>:<pregunta>:<1-5 | bajo>
    survey_id: UUID; question: Question; value: int | Literal["bajo"]
@dataclass(frozen=True)
class SurveyRow:
    salon: int | None; banquet: int | None; service: int | None; comment: str | None
def apply_tap(row: SurveyRow, tap: SurveyTap) -> tuple[SurveyRow, tuple[dict, ...]]: ...
```

**Por qué la asistencia vive en `closure_json` y no en una columna.** Solo la lee A10, y así el cierre tiene un solo dueño. En la Fase 4 el escáner llena el mismo campo (Q14).

**Estados imposibles, cerrados en la base (§4.1):**
- CANCELLED ⇔ `cancelled_at` no nulo;
- CLOSED ⇔ `closed_at`, `closure_json` y `survey_due_at` no nulos;
- `guest_data_purged_at` solo con CLOSED o CANCELLED.

---

## 4. Modelo de datos y migración

### 4.1 `0026_sprint11b_cierre_cancelacion_encuesta_retencion`

| Tabla | Cambio | Fuente |
|---|---|---|
| `events` | `status` enum `event_status` (CONFIRMED/CLOSED/CANCELLED) `NOT NULL DEFAULT 'CONFIRMED'`. Los eventos que ya existen quedan CONFIRMED | Q1 · P-42 · Op §2.6 |
| `events` | Cancelación: `cancelled_at timestamptz`, `cancelled_by` FK users `ON DELETE SET NULL`, `cancel_reason Text` (1 a 500), `cancel_days_before Integer`, `refund_percentage Numeric(5,2)`, `paid_total_at_cancel Money`, `refund_amount Money`, `notify_guests Boolean` | P-42 · PLAN §7 |
| `events` | Cierre: `closed_at timestamptz`, `closed_by` FK users `ON DELETE SET NULL`, `closure_json JSONB` (`Closure`), `survey_due_at timestamptz` | Op §2.6 · Q13 · Q14 |
| `events` | Retención: `guest_data_purged_at timestamptz` | P-45 · Q16 |
| `events` | `CHECK`: `(status = 'CANCELLED') = (cancelled_at IS NOT NULL)`; `(status = 'CLOSED') = (closed_at IS NOT NULL AND closure_json IS NOT NULL AND survey_due_at IS NOT NULL)`; `guest_data_purged_at IS NULL OR status <> 'CONFIRMED'` | Diseño (§3) |
| `events` | Se cambia `uq_events_location_date` por el índice único parcial `uq_events_location_date_active (location_id, event_date) WHERE status <> 'CANCELLED'`: cancelar libera la fecha | P-42 · PLAN §7 |
| `events` | Índice `ix_events_retention (status, event_date) WHERE guest_data_purged_at IS NULL` y `ix_events_survey_due (survey_due_at) WHERE status = 'CLOSED'` | §4.4, §5.3 |
| `payment_kind` | `ALTER TYPE … ADD VALUE 'REFUND'`. En PostgreSQL el valor nuevo no se puede usar en la misma transacción: la migración no inserta REFUND | P-42 |
| `survey_responses` *(nueva, P-46)* | `id`, `tenant_id`, `event_id` FK `ON DELETE CASCADE`, `guest_id` FK guests `ON DELETE CASCADE` `NULL` (NULL = el anfitrión), `salon`, `banquet`, `service` `SmallInteger NULL CHECK (… BETWEEN 1 AND 5)`, `comment Text NULL CHECK (length ≤ 1000)`, `sent_at`, `rated_at` (la tercera calificación), `comment_at`, `created_at` | P-46 · Op §2.6 · PLAN §4 C05 |
| `survey_responses` | ⚠ **Dos índices únicos parciales** en lugar de `UNIQUE(event_id, guest_id)`: `(event_id, guest_id) WHERE guest_id IS NOT NULL` y `(event_id) WHERE guest_id IS NULL`. En PostgreSQL un `UNIQUE` con NULL deja pasar dos filas del anfitrión | Corrección a SPRINT11_DISENO §5.2 |

No se guarda el teléfono en `survey_responses`. Sale de `guests.phone` o de `leads.phone` (el anfitrión) al enviar, así P-45 no tiene otra copia que borrar.

### 4.2 Lo que se borra o anonimiza (P-45, Q16)

**Cuándo.**
- El evento es **CLOSED o CANCELLED**. Uno CONFIRMED nunca entra, aunque su fecha ya haya pasado (regla B8).
- `tenant_today ≥ event_date + 90 días`, en la zona del salón. P-45 dice "90 días después del evento" (ver Q36 para los cancelados).
- Si es CLOSED, ya pasó `survey_due_at + 24 h`: la encuesta ya salió y su ventana para el comentario ya cerró (regla B10).
- `guest_data_purged_at` es NULL.

**Qué se borra.**

| Dato | Qué pasa | Quién |
|---|---|---|
| `guests.phone` de las filas de ese evento | `NULL` | core-api, fase 3 |
| `invitations.whatsapp_msg_id` de esas filas | `NULL`: apunta a un mensaje que ya no existe | core-api, fase 3 |
| `whatsapp.wa_messages` del contacto de cada teléfono que se puede borrar, creados hasta la hora de corte, y sus `bot_turns` | Se borran | broker, fase 2 |
| `whatsapp.wa_contacts` de ese teléfono | Se borra solo si ya no le quedan mensajes | broker, fase 2 |
| `events.guest_data_purged_at` | `now()` | core-api, fase 3 |

**Qué se queda** (P-45 habla solo de teléfonos y conversaciones; lo demás va en Q34):
- nombres, pases, RSVP, reparto, mesa, alergias y silla de GUESTS;
- `qr_code_hash`, `sent_at` y `confirmed_at` de INVITATIONS;
- las calificaciones y el comentario de `survey_responses`;
- `closure_json`, los pagos, el lead y EVENT_DETAILS.

**Teléfonos que no se borran de la conversación.** Sus `guests.phone` de este evento sí quedan en NULL:
- el teléfono de un **lead** del salón (`leads.phone` o `wa_contacts.lead_id`). Op §2.6 pide el historial comercial; ver Q35;
- el teléfono de un invitado de **otro evento** del salón cuyos datos siguen vigentes, es decir CONFIRMED, o CLOSED o CANCELLED sin `guest_data_purged_at` (regla B9).

### 4.3 Fases de P-45 (idempotentes)

1. **Elegir** (core-api, `POST /internal/retention/due`).
   - Toma con `FOR UPDATE SKIP LOCKED` hasta 20 eventos que cumplen §4.2.
   - Devuelve `[{event_id, cutoff, phones}]`, donde `phones` son los teléfonos que se pueden borrar y `cutoff = now()`.
2. **Borrar** (broker).
   - Por cada teléfono, con `FOR UPDATE` sobre su `wa_contacts`, borra los mensajes con `created_at ≤ cutoff` y luego el contacto, si quedó vacío.
   - Un mensaje que entró después del corte, por ejemplo la invitación de otro evento, se queda (regla B9, guarda CORTE).
3. **Terminar** (core-api, `POST /internal/retention/{event_id}/done`).
   - Pone los NULL y `guest_data_purged_at`.
   - Repetirla no cambia nada.

Si el broker se cae entre fases, el siguiente tick empieza de nuevo. Borrar lo ya borrado no hace nada.

---

## 5. Endpoints y flujos

### 5.1 Portal (`/api/v1`, sesión con CSRF)

| Método y ruta | Quién | Qué | Errores |
|---|---|---|---|
| `GET /events/{id}/cancellation` | ADMIN | `CancellationQuote` para el diálogo de A10 | 409 `EVENT_CLOSED`, 409 `EVENT_DATE_PASSED` |
| `POST /events/{id}/cancel` | ADMIN | `{reason, notify_guests}` → §5.2. ⚠ **Idempotente:** con el evento ya CANCELLED responde 200 con lo guardado y `replayed: true`. No vuelve a avisar ni a calcular | 409 `EVENT_CLOSED`, 409 `EVENT_DATE_PASSED` (Q12) |
| `POST /events/{id}/close` | ADMIN, SALES | `ClosureIn` → `Closure`, `status = CLOSED`, `survey_due_at`. Con el evento ya CLOSED responde 200 con lo guardado y `replayed: true`. El cierre es el "visto bueno final" (Op §2.6) y no se edita (Q40) | 409 `EVENT_CANCELLED`, 409 `EVENT_NOT_HELD_YET` antes del día del evento (Q30), 422 insumo de otro salón o archivado |
| `GET /events/{id}/closure` | ADMIN, SALES | Lo que pinta A10: el `Closure` guardado, o una vista previa con lo que ya hay. Incluye el saldo de la cotización (`total − paid_total`) y las personas confirmadas de B01 | — |
| `GET /events/{id}/survey` | ADMIN, SALES | Las respuestas de C05: por destinatario y el promedio de cada pregunta. A10 muestra cuántas salieron y cuántas se contestaron | — |
| `POST /quotations/{id}/payments` *(existe)* | ADMIN, SALES | `kind = REFUND` solo con el evento CANCELLED y `sum(REFUND) + amount ≤ events.refund_amount`, bajo el `FOR UPDATE` de la cotización que **ya existe** (`quotations.py:344`). Con el evento CANCELLED, otro `kind` responde 409 (Q38) | 409 `EVENT_NOT_CANCELLED`, 422 `REFUND_EXCEEDED` |

### 5.2 Cancelar (P-42), en una transacción

1. `SELECT … FOR UPDATE` sobre la **cotización** y luego sobre el **evento**. Es el mismo orden que `register_payment`, así no hay interbloqueo, y `paid_total` no cambia mientras se calcula (guarda `CANDADO_CANCELAR`).
2. Si ya está CANCELLED: devuelve lo guardado (`replayed`). Si está CLOSED: 409.
3. `days_before = event_date − clock.tenant_today(tenant)`. Con `days_before < 1`: 409 `EVENT_DATE_PASSED` (Q12, guarda `ANTES_DE_LA_FECHA`). Se cuenta en la zona del salón (guarda `DIA_DEL_SALON`).
4. `refund_percentage = pricing.refund_percentage(rules.cancellation_policy_json, days_before)` y `refund_amount = money(paid_total × % / 100)`. Las dos cifras y `paid_total_at_cancel` se guardan: el tope del REFUND nunca se recalcula.
5. `status = CANCELLED` con quién, cuándo, motivo y `notify_guests`. El lead se queda en WON con una nota en su bitácora (P-42).
6. Se encola **un** `SEND_CANCEL_NOTICE` (plantilla `aviso_cancelacion`): al anfitrión con monto y porcentaje. Si `notify_guests`, cada invitado con `invitations.sent_at` no nulo (R3b del Sprint 11) queda en `cancel_notices` y sale con `cancel-notices/due`, enseguida o en el siguiente ciclo.

### 5.3 Cerrar (Op §2.6, Q14)

1. `FOR UPDATE` sobre el evento. Solo desde CONFIRMED y con `tenant_today ≥ event_date` (guarda `CIERRE_DESDE_EL_DIA`, Q30).
2. Cada extra se valida contra `decoration_catalog` del salón (no archivado) y se copia nombre, unidad y precio, como `QUOTATION_ITEMS`. Las horas extra son los insumos `POR_HORA` que ya existen ("horas extra de salón, personal y barra libre", `ChargeUnit`). El excedente de invitados usa la tolerancia y el precio **congelados** en `quotations.breakdown_json` (Op §3.1). Ver Q32.
3. `event_lifecycle.closure(...)` calcula el total con el IVA de la cotización. **No se cobra ni se manda al cliente** (Q14: "contabiliza").
4. `status = CLOSED`, `closed_at`, `closed_by`, `closure_json` y `survey_due_at = survey_due_at(closed_at, event_date, zona)`. Es la primera 10:00 del salón después del cierre, y nunca antes de las 10:00 del día siguiente al evento (Q13 y Q29).
5. El lead se queda en WON con "Evento cerrado" en la bitácora: el historial comercial y el re-engagement de Op §2.6.

### 5.4 Internos (broker → core-api; firmados con `INTERNAL_SECRET`; fuera del OpenAPI)

| Ruta | Qué |
|---|---|
| `POST /internal/whatsapp/authorize-send` *(existe; cambia)* | Con `kind = GUESTS`: `guest = {invitation_id, purpose, qr_code_hash?}` o `guest = {survey_id, purpose: "SURVEY"}` en la encuesta y `{notice_id, purpose: "CANCEL_NOTICE"}` en el aviso a un invitado. Toma `FOR SHARE` del evento y exige `guest_flow.allows(event.status, purpose)` (guarda `GUARDA_POR_PROPOSITO`). Con SURVEY, además: `FOR UPDATE` de la fila de `survey_responses`, 409 `ALREADY_SENT` si ya tiene `sent_at`, y escribe `sent_at` al autorizar (guarda `ENCUESTA_UNA_VEZ`; el mismo patrón que R3b) |
| `POST /internal/whatsapp/surveys/due` *(nueva; reemplaza `guests/due-surveys`)* | Crea las filas de los eventos CLOSED con `survey_due_at ≤ now()` (`INSERT … ON CONFLICT DO NOTHING`): el anfitrión y cada fila CONFIRMED con teléfono. Devuelve las filas sin `sent_at` de eventos con `survey_due_at` en los últimos 2 días, con las variables de la plantilla y el teléfono: hasta 50 por salón, alternando salones. `cancel-notices/due` hace lo mismo con los avisos de cancelación. Dos ticks pueden recibir la misma fila; la autorización deja salir una |
| `POST /internal/whatsapp/send-failed` *(nueva)* | `{tenant_id, guest?}`. El proveedor no aceptó un mensaje autorizado: descuenta 1 del uso del mes y regresa la marca. Encuesta y aviso vuelven a la lista con espera y tope (`app/outgoing.py`); invitación y pase quedan sin enviar |
| `POST /internal/whatsapp/surveys/tap` *(nueva)* | `{tenant_id, phone, tap}`. Revisa que la fila sea del tenant **y** de ese teléfono (el del invitado o el del lead), con el evento CLOSED. `FOR UPDATE` de la fila, `survey_flow.apply_tap`, guarda y devuelve los mensajes |
| `POST /internal/whatsapp/surveys/comment` *(nueva)* | `{tenant_id, phone, survey_id, text}`. Si la encuesta es de ese teléfono y no pasaron 24 h de la tercera calificación, guarda el texto (1,000 caracteres como máximo; un segundo mensaje se suma) y responde 200 con el mensaje de gracias y, a media encuesta, la pregunta que falta; `message` es null si ya se había agradecido. Con cada mensaje va `phase` (RATING, COMMENT o DONE). Si no, 404 y el broker sigue su ruta de siempre (Q9) |
| `POST /internal/retention/due` y `POST /internal/retention/{event_id}/done` *(nuevas)* | §4.3 |

### 5.5 Broker

- **`app/maintenance.py` (nuevo).** Un tick cada 5 min en el hilo del worker, que hoy solo lee la cola de Redis.
  - (1) `surveys/due` → `send_survey(item)` por `providers.send` con la plantilla `encuesta_evento`;
  - (2) `retention/due` → borrar → `done`.
  - Con dos réplicas del broker no se duplica nada: la encuesta la frena `ALREADY_SENT` y la retención usa `SKIP LOCKED`.
- **`guests_bot.is_tap`.** Acepta también `enc:`. Esos toques van a `surveys/tap` aunque el número sea un lead, como los `rsvp:*` (Q9).
- **Texto libre.** Si lo último que el salón le escribió a ese contacto fue de la encuesta (`survey_id` en `wa_messages.body`) y no pasaron 24 h, `survey_text.is_comment` decide con la fase guardada en `survey_phase` si el texto es el comentario (regla en DECISIONES, #72) y se llama a `surveys/comment`. Con 404 sigue la ruta de Q9.
- **`authorize-send` con SURVEY.** Cuenta contra `max_whatsapp_month` como todo mensaje (P-39). Con el cupo agotado sale primero el anfitrión y luego los invitados que alcancen, y A10 muestra cuántos no salieron (Q37).

### 5.6 Web

- **A10** `/eventos/[id]/cierre` (mockup `A10-cierre-evento`, tokens de IDENTIDAD_VISUAL):
  - "Resumen y control de aforo", con contratados, tolerancia, umbral y **asistentes reales capturados a mano** (Q14);
  - "Conciliación de consumos", con los extras del catálogo;
  - "Cerrar evento", y "Cancelar evento" con su diálogo y `CancellationQuote` (`useConfirm`, PLAN §7);
  - la tarjeta "Encuesta de satisfacción" con la hora programada y los destinatarios, y después de enviada, las respuestas.
  - **Sin** "Generar cargo final y enviar al cliente" (Q14). Lo demás del mockup que no está en los documentos va en Q31.
- **A04 y A01.** Un CANCELLED no cuenta como fecha ocupada y A04 lo muestra tachado (Q12).
- **B01 y B03** con el evento CLOSED o CANCELLED: solo lectura, con un aviso.
- **Simulador.** `TEMPLATE_BUTTONS.encuesta_evento` y el texto de la plantilla, como ya hace con `invitacion_evento`. Es lo que el prototipo le agrega (§7.3).

---

## 6. Statechart y TLC

### 6.1 Diagrama (generado por el skill statechart, `11b_v1_ciclo`)

```mermaid
---
title: "Sprint 11b, ciclo de vida del evento (diseño final)"
---
stateDiagram-v2
  s0: Confirmado, antes de la fecha
  s1: Cancelado sin reembolso (0 %)
  s2: Cancelado, reembolso por registrar
  s3: Confirmado, ya fue el día del evento
  s4: Cancelado, reembolso registrado
  s5: Cerrado
  s6: Confirmado sin cerrar, 90 días después
  s7: Cerrado, encuesta por salir
  s8: Cerrado, encuesta enviada
  s9: Cancelado sin reembolso (0 %) (teléfonos y conversaciones borrados)
  s10: Cancelado, reembolso por registrar (teléfonos y conversaciones borrados)
  s11: Cancelado, reembolso registrado (teléfonos y conversaciones borrados)
  s12: Cerrado, encuesta enviada (teléfonos y conversaciones borrados)
  [*] --> s0
  s0 --> s1: El ADMIN cancela
  s0 --> s2: El ADMIN cancela
  s0 --> s3: Llega el día del evento
  s2 --> s4: El ejecutivo registra el reembolso
  s3 --> s5: El coordinador cierra el evento (asistencia a mano)
  s3 --> s6: Pasan 90 días desde el evento
  s5 --> s7: Llegan las 10:00 del día siguiente al cierre
  s6 --> s5: El coordinador cierra el evento (asistencia a mano)
  s7 --> s8: Sale la encuesta
  s1 --> s9: P-45 borra teléfonos y conversaciones
  s2 --> s10: P-45 borra teléfonos y conversaciones
  s10 --> s11: El ejecutivo registra el reembolso
  s4 --> s11: P-45 borra teléfonos y conversaciones
  s8 --> s12: P-45 borra teléfonos y conversaciones
```

Cómo se lee:
- Cancelar solo sale de "antes de la fecha" y cerrar solo desde el día del evento, así que las dos salidas no se cruzan.
- "Confirmado sin cerrar, 90 días después" **no** tiene flecha de P-45: un evento vigente nunca se borra. Ver Q30, "eventos que nadie cierra".
- Un evento cerrado solo se borra después de "encuesta enviada".

El diagrama sale de la configuración `Sprint11b_ciclo.cfg`: un clic, sin la cola de mensajes ni otro evento, en 45 estados. Así cabe en el tope de 500 estados del skill. No dibuja los pasos que no cambian lo que ve el lector: los de la cola de mensajes, el segundo clic y las fases internas de P-45.

### 6.2 Reglas (`docs/sprint11/Sprint11b.tla`)

| # | Regla (invariante de TLC) | Cómo se cumple |
|---|---|---|
| B0 | **CLOSED y CANCELLED son finales** (`EstadoFinalNoCambia`) | Cancelar y cerrar revisan el estado bajo `FOR UPDATE` en la misma transacción que escriben |
| B1 | **Un evento CLOSED o CANCELLED no manda invitaciones, pases ni encuestas, salvo la encuesta de un CLOSED** (`EnviosSegunEstado`) | `authorize-send` revisa `ALLOWED[status]` bajo `FOR SHARE` del evento en **cada** mensaje, no al encolar. Lo que estaba en la cola sale SKIPPED |
| B2 | **Lo que la tabla permite sí sale**: la encuesta de un CLOSED, el aviso de un CANCELLED y el texto de Q12 (`NoBloqueaLoPermitido`) | La tabla por propósito reemplaza a `accepts_guest_messages` |
| B3 | **Reembolso 80/50/0 % por días en la zona del salón** (`Reembolso80_50_0`) | `clock.tenant_today`; el porcentaje sale de `pricing.refund_percentage` |
| B4 | **Solo se cancela antes de la fecha del evento** (`CancelaSoloAntes`, Q12) | `days_before ≥ 1`, revisado bajo el candado |
| B5 | **Solo se cierra desde el día del evento** (`CierraSoloDesdeElDia`, Q30) | `tenant_today ≥ event_date` |
| B6 | **Cancelar dos veces da un solo aviso y un solo reembolso** (`UnAvisoDeCancelacion`, `UnSoloReembolso`) | Candado + "repetir devuelve lo guardado". El REFUND pasa por el `FOR UPDATE` de la cotización con tope `refund_amount` |
| B7 | **Una encuesta por destinatario** (`UnaEncuesta`) | `authorize-send` con SURVEY revisa y escribe `sent_at` bajo `FOR UPDATE` de la fila |
| B8 | **P-45 nunca borra un evento vigente** (`RetencionSoloTerminados`) | `retention/due` filtra `status IN ('CLOSED','CANCELLED')`, más el `CHECK` de §4.1 |
| B9 | **P-45 no borra la conversación de un invitado de otro evento vigente** (`NoBorraConversacionDeOtroEvento`) | Teléfonos protegidos (§4.2) **y** hora de corte (§4.3) |
| B10 | **La encuesta de un CLOSED sale antes de que P-45 borre los teléfonos** (`EncuestaAntesDeBorrar`) | P-45 espera `survey_due_at + 24 h` |

Además TLC revisa `NoDeadlock`: todo estado tiene un paso o es final.

### 6.3 Caminos que rompen cada regla sin su guarda (TLC, `docs/sprint11/reporte_tlc.txt`)

Cada fila es la corrida del diseño final **sin una guarda**. Cada guarda que se quita rompe su regla, con el camino más corto que encontró TLC.

| Corrida | Rompe | Camino más corto |
|---|---|---|
| `v1_sin_DIA_DEL_SALON` | B3 | El ADMIN cancela → "Cancelado sin reembolso (0 %)". Con `date.today()` en UTC, de noche ya es mañana: a 30 días después de las 18:00 cuenta 29 y da 0 % en vez de 50 % (a 91 días da 50 % en vez de 80 %) |
| `v1_sin_ANTES_DE_LA_FECHA` | B4 | Llega el día del evento → **el ADMIN cancela** |
| `v1_sin_CIERRE_DESDE_EL_DIA` | B5 | **El coordinador cierra** antes de la fecha |
| `v1_sin_CANDADO_CANCELAR` | B0, B4, B6 | B6: dos ADMIN (o un doble clic) tocan Cancelar → los dos leen CONFIRMED → **los dos escriben**: dos avisos al anfitrión y a los invitados. B0: Cancelar lee → llega el día → **el coordinador cierra** → la cancelación vieja escribe y un evento cerrado queda cancelado. B4: la lectura fue antes de la fecha y la escritura después. B6 (reembolso): las dos escrituras cruzan un cambio de día; el reembolso se registró con 80 % y la segunda escritura deja 0 % |
| `v1_sin_CANDADO_REEMBOLSO` | B6 | Cancela → dos ejecutivos tocan Registrar reembolso → los dos leen "nada registrado" → **se registra dos veces** |
| `v1_sin_ENCUESTA_UNA_VEZ` | B7 | Cierra → 10:00 → dos ticks toman la misma fila → **sale dos veces** |
| `v1_sin_SOLO_TERMINADOS` | B8 (y B10) | Llega el día → pasan 90 días **sin que nadie cierre** → P-45 borra un evento CONFIRMED. Si luego se cierra, la encuesta ya no tiene a quién ir |
| `v1_sin_TELEFONO_COMPARTIDO` | B9 | Cancela → 90 días → **otro evento invita al mismo teléfono** → P-45 elige → el broker borra también la invitación del otro evento |
| `v1_sin_CORTE` | B9 | Cancela → 90 días → P-45 elige (el otro evento todavía no existe) → **otro evento invita al mismo teléfono** → el broker borra el contacto completo |
| `v1_sin_ESPERA_ENCUESTA` | B10 | 90 días → se cierra tarde → **P-45 borra antes de las 10:00** → la encuesta ya no tiene teléfonos |
| `v1_guarda_actual` (el código del Sprint 11 con `events.status`) | B2 (y B10) | El ADMIN cancela → un invitado toca un botón viejo → **authorize-send rechaza la respuesta**: nunca llega "Este evento fue cancelado…" (Q12). Con un CLOSED, **rechaza la encuesta**, que nunca sale y P-45 la alcanza (B10) |
| `v1_guarda_al_encolar` | B1 | Se encola la invitación → **el ADMIN cancela** → sale la invitación. Para un CLOSED es igual: el camino es el de R3 del Sprint 11 |
| `v0_sin_guardas` | B0, B1, B3, B4, B5, B6, B7, B8, B9, B10 | Los mismos caminos. B2 queda sin revisar: TLC para cada corrida en 100,000 estados después del primer camino roto |

**Resultado (medido, 22/11/2026, TLC 2.19 con un worker por corrida).**
- Con todas las guardas, `11b_v1_final` cumple las 12 reglas y `NoDeadlock` en **9,776 estados distintos**.
- `11b_v1_ciclo` las cumple en 45 estados.
- El modelo del Sprint 11 (`Sprint11.tla`) no cambió y sigue cumpliendo sus 14 reglas en 15,690 estados. Las 15 corridas del 11b están en el mismo reporte.

### 6.4 Lo que el modelo deja fuera

- **Un evento, un destinatario de la encuesta y una fila de invitados.** Las filas no comparten estado entre sí; cada una tiene su candado.
- **El tiempo en tres pasos:** antes de la fecha, desde el día del evento y 90 días después. Los días de anticipación al cancelar son valores sueltos: 100, 91, 90, 60, 30, 29, 10 y 1, a mediodía o después de las 18:00.
- **El doble cierre.** Sigue el mismo patrón que la cancelación (candado + repetir devuelve lo guardado), así que no se modeló aparte.
- **Los textos, los montos y el cupo** (Q37).
- **El teléfono que también es lead (Q35).** Es una condición fija: si es lead, el broker no borra la conversación.
- **El gemelo en Python.** El 11b no lo tiene: el diagrama lo dibuja el skill con la configuración de ciclo, que cabe en su tope de 500 estados.

### 6.5 Cómo se vuelve a generar

```sh
cd docs/sprint11
TLA2TOOLS=<ruta>/tla2tools.jar STATECHART=<pstack>/skills/statechart/scripts/statechart.ts \
  sh correr_tlc.sh <carpeta nueva fuera del repo> > reporte_tlc.txt
```

- Corre las 13 variantes del Sprint 11 y las 15 del 11b, cada una con un worker de TLC, y copia el diagrama del 11b a `flujo_evento_11b.mmd`.
- Para una sola corrida a mano: `java -XX:+UseParallelGC -cp tla2tools.jar tlc2.TLC -workers 2 -config Sprint11b.cfg Sprint11b.tla`, en 1 s.
- Cuando exista el código, cada camino de §6.3 se vuelve una prueba que lo recorre contra el core-api (skill statechart, "replay"). B6 y B7 son pruebas de concurrencia con dos sesiones, como `test_enlace_del_anfitrion_dos_usos_*`.

---

## 7. C05 · formato de la encuesta (Q13)

### 7.1 El problema

Son 3 calificaciones de 1 a 5: salón, banquete y atención (PLAN §4, Op §2.6), más un comentario. Hay dos límites:
- Un mensaje de botones de WhatsApp lleva **3 botones como máximo**.
- La encuesta sale al día siguiente, fuera de la ventana de 24 h, así que **el primer mensaje tiene que ser la plantilla** `encuesta_evento` (P-39). Sus botones de respuesta rápida tienen título fijo, aprobado en Meta, y *payload* dinámico, como `invitacion_evento`.

Cuando el invitado toca un botón, la ventana se abre y lo demás sale como mensajes interactivos.

### 7.2 Tres formas y sus toques

Los toques son en un teléfono real. Los cuenta `node docs/sprint11/c05/encuesta_c05.mjs` sobre las 125 combinaciones.

| Forma | 5,5,5 | 4,4,4 | 5,4,3 | 2,1,2 | mín. | máx. | promedio |
|---|---|---|---|---|---|---|---|
| **A** · [Bien] [Regular] [Malo]; Bien abre [5] [4] y Malo abre [2] [1] | 6 | 6 | 5 | 6 | 3 | 6 | 5.40 |
| **B** · [5 · Excelente] [4 · Muy bien] [1 a 3]; "1 a 3" abre [3] [2] [1] | **3** | **3** | 4 | 6 | 3 | 6 | **4.80** |
| **C** · plantilla con [Calificar] y una lista de 1 a 5 por pregunta | 7 | 7 | 7 | 7 | 7 | 7 | 7.00 |

- **C** cuesta 2 toques por pregunta: abrir la lista y elegir. Q4 ya lo vio con los platillos. Además el simulador **cuenta mal la lista**: dibuja sus filas como botones, así que ve un toque menos por pregunta. El prototipo lo marca en rojo.
  - Meta deja poner hasta 10 respuestas rápidas en una plantilla. Con más de 3, WhatsApp las dobla en "Ver todas las opciones", así que sigue costando 2 toques (inferido de la documentación de Meta; falta verlo en un teléfono, como en Q4).
- **A** es simétrica, pero obliga a 2 toques para cualquier 4 o 5.
- **B** da 1 toque a 4 y 5, y 2 toques a 1, 2 y 3.

### 7.3 Elegida: B

**Por qué B.**
- Es la de menos toques en promedio (4.80) y la única que hace la encuesta completa en **3 toques** cuando todo salió bien.
- Usa botones, como Q4, sin listas.
- Cada toque es determinista, igual que el RSVP.

**Lo que cuesta.** Dar una calificación baja cuesta un toque más que una alta. Puede subir un poco el promedio de las respuestas (inferido, no medido). Si MrM prefiere el costo parejo, la alternativa es A.

**Prototipo.** Las burbujas salen de las reglas reales del simulador:
- `pantalla_c05.mjs` lee `options()` y `botText()` de `apps/web/app/(portal)/simulador-whatsapp/page.tsx`, las transpila con el TypeScript de `apps/web` y les agrega lo que el 11b les agrega: los títulos de la plantilla y su texto.
- Pinta el mismo marcado con el CSS ya compilado de `apps/web`.
- Toma la captura con el Chromium de Playwright de `apps/web`, sin arrancar la app.

Archivos:
- `docs/sprint11/c05/c05_opcion_B.png`: la forma elegida, salón 5, banquete 4, atención 2, en 4 toques;
- `docs/sprint11/c05/c05_opciones.png`: las tres, con la misma respuesta;
- `docs/sprint11/c05/encuesta_c05.mjs`: los mensajes exactos de Meta, `apply` (el bosquejo de `survey_flow.apply_tap`) y la autoprueba;
- `docs/sprint11/c05/pantalla_c05.mjs`: lo vuelve a dibujar.

El simulador muestra `*salón*` con asteriscos: no pinta las negritas de WhatsApp. Pasa igual con los mensajes de hoy.

**Mensajes de B (formato de Meta; los textos van en Q28).**
1. Plantilla `encuesta_evento`.
   - Cuerpo con `{{1}}` nombre, `{{2}}` evento y `{{3}}` recinto: "¡Gracias por celebrar con nosotros, {{1}}! Fue un gusto recibirlos en {{2}} en {{3}}. ¿Cómo calificas el *salón*?"
   - Respuestas rápidas `5 · Excelente`, `4 · Muy bien` y `1 a 3`, con *payload* `enc:<survey_id>:salon:5|4|bajo`.
2. Botones "¿Y el *banquete*?" y luego "¿Y la *atención* del personal?", con los mismos 3 botones (`enc:<id>:banquet:…`, `enc:<id>:service:…`).
3. Con "1 a 3": "¿Cuál le das?" con `3 · Regular`, `2 · Malo` y `1 · Muy malo`.
4. Después de la tercera: "¡Gracias! ¿Algo que podamos mejorar? Escríbelo aquí (opcional)." El texto que llegue en las 24 h siguientes es el comentario, y el bot contesta "¡Gracias por tu comentario! …".

**Reglas de `survey_flow.apply_tap`.**
- El último toque de una pregunta gana.
- La pregunta siguiente sale solo la primera vez que se contesta la anterior.
- Tocar otra vez un botón viejo cambia la calificación y responde "Anotado.".
- Un toque de un evento que no está CLOSED se rechaza.

---

## 8. A qué le pega (blast radius, leído en el código el 22/11/2026)

| Dónde | Qué cambia | Por qué |
|---|---|---|
| `app/guest_flow.py:100-103` `accepts_guest_messages` | Se reemplaza por `allows(status, purpose)` y se borra, con sus 4 llamadas: `guest_flow.py:143`, `routers/events.py:202`, `routers/guest_tools.py:131` y `:218` | B1, B2. Hoy siempre es verdadero (atajo del Sprint 11) |
| `app/guest_flow.py:143` (rechazo `EVENT_NOT_OPEN`) | El texto depende del estado: CANCELLED, el de Q12; CLOSED, el de Q33 | Hoy un toque de un evento cerrado diría "fue cancelado" |
| `routers/guest_tools.py:203-230` `authorize_guest_message` | La tabla por propósito; `survey_id` para SURVEY; `ALREADY_SENT` | B1, B2, B7 |
| `routers/guest_tools.py:125-131` `guest_by_phone` | Sin cambio de lógica: con la tabla, un invitado de un CLOSED o CANCELLED ya no cuenta como vigente (Q9) | — |
| `app/agenda.py:36` (`ensure_date_free`) y `:51-52` (fecha tomada en B04) | `Event.status <> CANCELLED` | Cancelar libera la fecha (P-42) |
| `routers/bot_tools.py:120` (disponibilidad del bot comercial) | `Event.status <> CANCELLED` | idem |
| `routers/calendar.py:43-45` (A04) | Devuelve el `status`; A04 tacha los CANCELLED y no los cuenta como ocupados; la suma de pagos sin REFUND | Q12 |
| `routers/dashboard.py:97` (eventos del mes), `:105` (pagado por cotización), `:108-109` (próximos eventos) | Sin CANCELLED en "eventos del mes" ni en "próximos"; pagado sin REFUND. `:101-103` (anticipos) ya filtra DEPOSIT y no cambia | Q12 |
| `routers/quotations.py:88` (`paid_total`), `:351-352` (tope del total), `:360` (el anticipo crea el evento) | Una sola función `payments.paid_total(payments)` que deja fuera REFUND, y `refunded_total` aparte, para las 4 sumas. REFUND con su tope y solo con CANCELLED | Un reembolso no es un pago (SPRINT11_DISENO §5.2) |
| `routers/whatsapp.py:131-133` (`event_docs`, RAG EVENTO) | Solo eventos CONFIRMED | Un evento cancelado no debe contestar dudas |
| `routers/events.py:44-55` (`_event_out`, lista de eventos) | Devuelve `status`, `closed_at`, `cancelled_at` | B01, B03 y A10 |
| `whatsapp-broker/app/guests_bot.py:28` (`is_tap`) | Acepta `enc:`; ruta a `surveys/tap` | C05 |
| `whatsapp-broker/app/worker.py:113-122` (`run_forever`) | Llama a `maintenance.tick()` cada 5 min | C05, P-45 |
| `whatsapp-broker/app/outbound.py` | `send_survey(item)` y `SEND_CANCEL_NOTICE` | C05, P-42 |
| `whatsapp-broker` catálogo semilla de `WA_TEMPLATES` | `encuesta_evento` (3 variables, 3 respuestas rápidas) y `aviso_cancelacion` | P-39 |
| `apps/web/app/(portal)/simulador-whatsapp/page.tsx:22` y `botText` | `TEMPLATE_BUTTONS.encuesta_evento` y su texto | §7.3 |
| `.claude/skills/verify-salon-studio/features/` | Recetas nuevas: `cierre-a10.md`, `encuesta-c05.md`, `cancelacion.md` | CLAUDE.md, "Terminado" |

---

## 9. Cambios frente a SPRINT11_DISENO.md (⚠)

1. **`POST /events/{id}/cancel` repetido** pasa de 409 a **200 con lo guardado**: cancelar dos veces es idempotente, con un solo aviso y un solo reembolso. Con el evento CLOSED sigue siendo 409.
2. **`survey_responses`**: dos índices únicos parciales en lugar de `UNIQUE(event_id, guest_id)`, que dejaba dos filas del anfitrión.
3. **`accepts_guest_messages` desaparece**: la tabla `ALLOWED` la reemplaza. Con el código de hoy, la encuesta y el texto de Q12 nunca saldrían (§6.3).
4. **`guests/due-surveys` pasa a `surveys/due`**, y la encuesta se autoriza por `survey_id`. El anfitrión no tiene invitación.
5. **`events`** suma `cancel_days_before`, `paid_total_at_cancel`, `notify_guests`, `survey_due_at` y `guest_data_purged_at`, y los `CHECK` de estado.

---

## 10. Pendientes para MrM (los documentos no lo dicen)

| # | Pregunta | Propuesta mientras tanto |
|---|---|---|
| **Q28** | Textos de C05: botones (`5 · Excelente`, `4 · Muy bien`, `1 a 3`, `3 · Regular`, `2 · Malo`, `1 · Muy malo`), las 3 preguntas, el cuerpo de la plantilla, la invitación al comentario y el gracias | Los de §7.3. ¿Se aprueba la **forma B**? |
| **Q29** | "Al día siguiente": Op §2.6 lo pone después del cierre y PLAN §10 dice "al día siguiente del cierre". Si el evento termina a las 03:00 y se cierra a las 04:00, ¿sale ese mismo día a las 10:00 o al otro? | La primera 10:00 del salón después del cierre, nunca antes de las 10:00 del día siguiente al evento. Así coincide con C05 ("día siguiente al evento") y con A10 ("programada para mañana a las 10:00") |
| **Q30** | ¿Desde cuándo se puede cerrar? ¿Qué pasa con un evento que **nadie cierra**? | Desde el día del evento (`tenant_today ≥ event_date`). Uno sin cerrar se queda CONFIRMED: no sale encuesta y **P-45 no lo toca** (Q16). Propuesta: un aviso "Eventos por cerrar" en las alertas de A01, sin cierre automático |
| **Q31** | El mockup A10 trae cosas que los documentos no tienen: checklist de inventario, reporte de daños, firma del coordinador, "depósito en garantía", factura CFDI, sugerencia de re-contacto por aniversario. El de C05 trae "¿Qué te gustó más?" y la reseña en Google | No entran. El "visto bueno final" de Op §2.6 es `closed_by` + `closed_at` |
| **Q32** | Conciliación: ¿los extras se eligen del catálogo del salón (las horas extra son los insumos `POR_HORA`) a su precio del día del cierre, con el IVA de la cotización? ¿El excedente es `max(0, asistentes − (contratados + tolerancia))` × `extra_guest_price`, con lo congelado en la cotización? | Sí a las dos. Es lo que A10 muestra: 275 reales contra 273 de umbral da 2 × $1,150 |
| **Q33** | Texto para un toque viejo de un evento **CLOSED**: el de Q12 dice "fue cancelado" | "Este evento ya terminó. ¡Gracias por acompañarnos!" |
| **Q34** | P-45 dice "teléfonos y conversaciones". ¿También borra los nombres, las **alergias** (dato de salud) y los comentarios de la encuesta? | Solo lo que dice P-45 (§4.2). Recomendación: borrar también `allergies`, porque es un dato sensible y después del evento ya no sirve |
| **Q35** | Si el teléfono de un invitado también es de un lead del salón, la conversación es una sola. ¿Se borra? | No: es historial comercial (Op §2.6). Su `guests.phone` de ese evento sí queda en NULL |
| **Q36** | ¿Desde cuándo cuentan los 90 días de un evento **cancelado**? ¿Desde la fecha que tenía o desde que se canceló? | Desde la fecha del evento, como dice P-45. Si se cancela con mucha anticipación, los teléfonos se quedan más tiempo |
| **Q37** | Si el cupo de WhatsApp del mes no alcanza para toda la encuesta: Q7 rechaza las invitaciones completas, pero la encuesta sale sola, sin nadie que la reintente | Primero el anfitrión, luego los invitados que alcancen; A10 muestra cuántos no salieron; sin reintento |
| **Q38** | Con el evento CANCELLED, ¿se puede registrar otro pago que no sea REFUND? | No (409). El reembolso se calculó sobre lo pagado al cancelar y no debe moverse |
| **Q39** | ¿Se puede cerrar con saldo pendiente de la cotización? | Sí. A10 lo muestra en rojo; el cobro sigue siendo del ejecutivo (P-16) |
| **Q40** | ¿Se puede corregir un cierre? | No: es el visto bueno final. Repetir el cierre devuelve lo guardado. Si hace falta corregir, sería un pendiente nuevo. **Cambió el 24/12/2026:** el ADMIN puede reabrirlo (DECISIONES, «Respuestas de MrM a la Fase 4») |
