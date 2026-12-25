"""Procesa los mensajes que entraron: bot (si la conversación no la tomó un humano) y respuesta por el proveedor.

Fallas: 5 intentos con espera creciente (2, 4, 8, 16 s) y luego la cola de fallidos (status DEAD), visible en
/plataforma. Lo que el core-api no autoriza (módulo apagado o límite del plan) no se reintenta: SKIPPED.
"""
import json
import logging
import threading
import time
import uuid
from datetime import date, timedelta
from typing import NamedTuple

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import JSONB

from app import bot, commercial, core_client, guests_bot, identity, tools
from app.config import MAX_ATTEMPTS
from app.db import bot_turns, channels, contacts, engine, messages
from app.providers import TemplateNotApproved, WindowClosed, send

log = logging.getLogger("broker.worker")
UNSUPPORTED = "Por ahora solo puedo leer mensajes de texto. ¿Me lo escribes, por favor?"


def _load(message_id: uuid.UUID):
    with engine.connect() as conn:
        row = conn.execute(select(messages, contacts.c.mode).join(contacts, contacts.c.id == messages.c.contact_id)
                           .where(messages.c.id == message_id)).first()
        if row is None:
            return None, None, None
        contact = conn.execute(select(contacts).where(contacts.c.id == row.contact_id)).first()
        channel = conn.execute(select(channels).where(channels.c.id == row.channel_id)).first()
    return row, contact, channel


def _set(message_id: uuid.UUID, **values) -> None:
    with engine.begin() as conn:
        conn.execute(update(messages).where(messages.c.id == message_id).values(**values))


def _finish(message_id: uuid.UUID, status: str, **values) -> None:
    """Ya no hay reintentos: lo que quedaba por enviar (enlaces firmados, pases) no se guarda en el mensaje."""
    body = messages.c.body
    for key in ("outs", "sent", "in_human", "before"):
        body = body - key
    _set(message_id, status=status, body=body, **values)


class Turn(NamedTuple):
    """Lo que el bot decidió contestar. Se guarda antes de enviar: un reintento sigue donde se quedó y no vuelve a aplicar
    el toque, la nota ni el comentario."""
    outs: list[dict]  # {payload, kind, guest?}
    model: str
    answer: str
    handoff: bool = False
    in_human: bool = False  # se manda aunque un vendedor tenga la conversación: toques, comentario y el propio paso a asesor
    contact: dict | None = None  # lo que cambia en wa_contacts


def _guest_turn(outs: list[guests_bot.GuestOut], in_human: bool) -> Turn:
    return Turn([o._asdict() for o in outs], "bot-invitados", "\n---\n".join(json.dumps(o.payload, ensure_ascii=False)[:2000] for o in outs),
                in_human=in_human)


def _decide(row, contact, body: dict, answer) -> Turn | None:
    tenant_id, text, reply_id = str(row.tenant_id), body.get("text"), (body.get("reply") or {}).get("id")
    if guests_bot.is_tap(reply_id):  # Q9: los toques rsvp:* y enc:* siempre van al flujo del invitado (§4)
        return _guest_turn(guests_bot.on_tap(tenant_id, contact, reply_id), in_human=True)
    comment = guests_bot.on_survey_comment(contact, text) if text and not reply_id else None
    if comment is not None:
        return _guest_turn(comment, in_human=True)
    if row.mode == "HUMAN":  # guardarrail 5: el vendedor tomó la conversación
        return None
    ctx, cancelled = guests_bot.lookup(contact)
    if ctx:  # Q9: lo que escribe o manda un invitado de un evento vigente va al bot de invitados
        outs = (guests_bot.on_text(tenant_id, identity.address(contact), text, ctx) if text
                else guests_bot.on_media(UNSUPPORTED, ctx["invitation_id"]))
        return _guest_turn(outs, in_human=False)
    notice = guests_bot.on_cancelled(text or "", cancelled) if cancelled and not reply_id else None
    if notice:
        return _guest_turn(notice, in_human=False)
    if not text and (survey := guests_bot.on_survey_media(contact, UNSUPPORTED)):
        return _guest_turn(survey, in_human=False)
    if not text:  # Op §2.1: quien empieza con un audio o una foto también es un prospecto
        lead = tools.find_or_create_lead(tenant_id, contact.phone, str(contact.id), first_name=contact.name)
        outs, state, lead_id, handoff = [commercial.Out(UNSUPPORTED)], dict(contact.state or {}), lead["lead_id"], False
    else:  # Sprint 10: bot comercial (Op §2.1-§2.3) sobre las herramientas del core-api; dudas con el RAG
        outs, state, lead_id, handoff = commercial.respond(tenant_id, contact.phone, contact.name, text, reply_id, dict(contact.state or {}),
                                                           date.today(), answer=answer, contact_id=str(contact.id))
    payloads = [outbound_payload(o) for o in outs]
    return Turn([{"payload": p, "kind": p["type"]} for p in payloads], "politica-comercial", "\n---\n".join(o.text for o in outs), handoff, handoff,
                {"state": state, "lead_id": uuid.UUID(str(lead_id)) if lead_id else None, **({"mode": "HUMAN"} if handoff else {})})


def _changes(loaded, now, turn: Turn) -> dict:
    """Lo que el turno cambia del contacto, sobre lo que otros cambiaron mientras el bot pensaba (se juntó con otra conversación)."""
    new = dict(turn.contact)
    base, mine = loaded.state or {}, new["state"]
    new["state"] = {k: v for k, v in now.state.items() if k not in base or k in mine} | {k: v for k, v in mine.items() if k not in base or base[k] != v}
    if now.lead_id not in (None, loaded.lead_id):
        del new["lead_id"]
    return new


def _save_turn(row, contact, body: dict, turn: Turn, t0: float) -> dict | None:
    """Guarda lo decidido. None si un vendedor tomó la conversación mientras el bot pensaba: ya no se le contesta."""
    body = {**body, "outs": turn.outs, "sent": 0, "in_human": turn.in_human}
    with engine.begin() as conn:
        conn.execute(insert(bot_turns).values(id=uuid.uuid4(), tenant_id=row.tenant_id, message_id=row.id, model=turn.model, device="-", retrieved=[],
                                              answer=turn.answer[:20000], handoff=turn.handoff, latency_ms=int((time.perf_counter() - t0) * 1000)))
        now = identity.current(conn, contact)
        if now and turn.contact:
            base, mine = contact.state or {}, turn.contact["state"]
            body["before"] = {k: [base.get(k), mine.get(k)] for k in base.keys() | mine.keys() if base.get(k) != mine.get(k)}
            conn.execute(update(contacts).where(contacts.c.id == now.id).values(**_changes(contact, now, turn)))
        if now and now.mode == "HUMAN" and not turn.in_human:
            return None
        conn.execute(update(messages).where(messages.c.id == row.id).values(body=body))
    return body


def _forget_turn(message_id: uuid.UUID) -> None:
    """La respuesta no salió (límite del plan, módulo apagado, sin red): el bot no da por dicho lo que el cliente nunca leyó y lo vuelve a
    ofrecer en el siguiente mensaje (#83). Si el turno pasó la conversación a un asesor, ahí se queda."""
    with engine.begin() as conn:
        row = conn.execute(select(messages).where(messages.c.id == message_id)).first()
        if row is None or "before" not in (row.body or {}) or row.body.get("sent"):
            return
        now = identity.current(conn, conn.execute(select(contacts).where(contacts.c.id == row.contact_id)).first())
        if now:  # solo lo que cambió ese turno y sigue igual: lo de su identidad y lo de un turno más nuevo se quedan
            state = now.state or {}
            undo = {k: old for k, (old, new) in row.body["before"].items() if state.get(k) == new}
            state = {k: v for k, v in (state | undo).items() if v is not None}
            conn.execute(update(contacts).where(contacts.c.id == now.id).values(state=state))


def _unsettled(contact) -> list:
    """Los avisos que deben llegar antes de contestarle: los suyos y el de quien tenía su número."""
    pending = contacts.c.state[identity.PENDING]
    with engine.connect() as conn:
        return list(conn.execute(select(contacts).where(contacts.c.tenant_id == contact.tenant_id, contacts.c.state.has_key(identity.PENDING),
                                                        (contacts.c.id == contact.id) | pending["lost"].has_key(contact.phone or ""))))


def settle(contact) -> None:
    """Avisa al core-api lo que cambió en la identidad del contacto. Repetirlo no cambia nada."""
    pending = contact.state[identity.PENDING]
    tools.settle_contact(str(contact.tenant_id), str(contact.id), pending)
    with engine.begin() as conn:  # solo lo que ya se avisó
        conn.execute(update(contacts).where(contacts.c.id == contact.id, contacts.c.state[identity.PENDING] == pending)
                     .values(state=contacts.c.state.op("-", return_type=JSONB)(identity.PENDING)))


def handle(message_id: uuid.UUID, answer=bot.answer) -> None:
    row, contact, channel = _load(message_id)
    if row is None or row.status != "QUEUED":
        return
    if unsettled := _unsettled(contact):
        for other in unsettled:
            settle(other)
        row, contact, channel = _load(message_id)
    body, t0 = row.body or {}, time.perf_counter()
    if "outs" not in body:
        turn = _decide(row, contact, body, answer)
        if turn is None:
            _finish(message_id, "DONE")
            return
        body = _save_turn(row, contact, body, turn, t0)
        if body is None:
            _finish(message_id, "DONE")
            return
    elif row.mode == "HUMAN" and not body["in_human"]:  # un vendedor la tomó entre el intento y el reintento
        _finish(message_id, "DONE")
        return
    for i, out in enumerate(body["outs"][body["sent"]:], start=body["sent"] + 1):
        guest = {"module": "GUESTS", "guest": out["guest"]} if out.get("guest") else {}
        send(channel, contact, out["payload"], kind=out["kind"], **guest)
        _set(message_id, body={**body, "sent": i})
    _finish(message_id, "DONE")


def process(queue, message_id: str, answer=bot.answer) -> None:
    mid = uuid.UUID(message_id)
    try:
        handle(mid, answer)
    except (core_client.SendBlocked, WindowClosed, TemplateNotApproved) as e:
        _forget_turn(mid)
        _finish(mid, "SKIPPED", last_error=f"{type(e).__name__}: {e}"[:500])
    except Exception as e:  # noqa: BLE001 · cualquier otra falla se reintenta y no se pierde el mensaje
        with engine.begin() as conn:
            attempts = conn.execute(update(messages).where(messages.c.id == mid).values(attempts=messages.c.attempts + 1,
                                                                                         last_error=f"{type(e).__name__}: {e}"[:500])
                                    .returning(messages.c.attempts)).scalar()
        if attempts is None:
            return
        if attempts >= MAX_ATTEMPTS:
            _forget_turn(mid)
            _finish(mid, "DEAD")
            queue.dead(message_id)
            log.error("mensaje %s a la cola de fallidos tras %s intentos", message_id, attempts)
        else:
            queue.push(message_id, delay=2 ** attempts)


RECOVER_AFTER = timedelta(minutes=2)  # más que cualquier respuesta del bot
RECOVER_EVERY_SECONDS = 60


def recover(queue) -> None:
    """Vuelve a encolar lo guardado que nadie atiende: Redis falló al recibirlo, o la base falló a media respuesta.
    shortcut: supone un solo worker; con varios, uno que tarde más de RECOVER_AFTER se repetiría."""
    with engine.connect() as conn:
        lost = conn.execute(select(messages.c.id).where(messages.c.direction == "IN", messages.c.status == "QUEUED",
                                                        messages.c.created_at < func.now() - RECOVER_AFTER)
                            .order_by(messages.c.created_at).limit(500)).scalars().all()
        unsettled = conn.execute(select(contacts).where(contacts.c.state.has_key(identity.PENDING)).limit(100)).all()
    for message_id in lost:
        queue.ensure(str(message_id))
    for contact in unsettled:  # si no ha vuelto a escribir, el salón igual tiene que ver su conversación en el lead correcto
        try:
            settle(contact)
        except Exception as e:  # noqa: BLE001 · el core-api no responde: el siguiente minuto se intenta otra vez
            log.warning("contacto %s sin avisar al core-api: %s", contact.id, type(e).__name__)


def run_forever(queue, stop: threading.Event) -> None:
    next_recover = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() >= next_recover:
                next_recover = time.monotonic() + RECOVER_EVERY_SECONDS
                recover(queue)
            due = queue.pop_due()
        except Exception:  # noqa: BLE001 · Redis caído: se espera y se vuelve a intentar
            log.exception("no se pudo leer la cola")
            due = []
        for message_id in due:
            try:
                process(queue, message_id)
            except Exception:  # noqa: BLE001 · la base o Redis fallaron al anotar el error: el hilo sigue y `recover` lo recoge
                log.exception("mensaje %s sin terminar", message_id)
        stop.wait(0.5 if not due else 0)


BUTTON_MAX, ROW_MAX = 20, 24  # límites de Meta: título de botón de respuesta y de fila de lista


def outbound_payload(out) -> dict:
    """Texto, botones (si todos caben en 20 caracteres) o lista (si alguno no cabe); nunca se corta un título."""
    if not out.buttons:
        return {"type": "text", "text": {"body": out.text}}
    body = {"text": out.text[:1024]}
    if all(len(b["title"]) <= BUTTON_MAX for b in out.buttons):
        return {"type": "interactive", "interactive": {"type": "button", "body": body,
                                                       "action": {"buttons": [{"type": "reply", "reply": b} for b in out.buttons]}}}
    rows = []
    for b in out.buttons:
        title = b["title"]
        if len(title) > ROW_MAX:  # "Apartar Salón Gran Imperial" → fila "Salón Gran Imperial" con la acción en la descripción
            verb, _, rest = title.partition(" ")
            title, extra = (rest, verb) if 0 < len(rest) <= ROW_MAX else (title[:ROW_MAX], title)
            rows.append({"id": b["id"], "title": title, "description": extra[:72]})
        else:
            rows.append({"id": b["id"], "title": title})
    return {"type": "interactive", "interactive": {"type": "list", "body": body,
                                                   "action": {"button": "Ver opciones", "sections": [{"title": "Opciones", "rows": rows}]}}}
