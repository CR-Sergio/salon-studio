"""Procesa los mensajes que entraron: bot (si la conversación no la tomó un humano) y respuesta por el proveedor.

Fallas: 5 intentos con espera creciente (2, 4, 8, 16 s) y luego la cola de fallidos (status DEAD), visible en
/plataforma. Lo que el core-api no autoriza (módulo apagado o límite del plan) no se reintenta: SKIPPED.
"""
import json
import logging
import threading
import time
import uuid
from datetime import date

from sqlalchemy import insert, select, update

from app import bot, commercial, core_client, guests_bot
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


GUEST_SEP = "\n---\n"


def _guest_turn(row, message_id: uuid.UUID, outs: list, t0: float) -> None:
    with engine.begin() as conn:
        conn.execute(insert(bot_turns).values(id=uuid.uuid4(), tenant_id=row.tenant_id, message_id=message_id, model="bot-invitados",
                                              device="-", retrieved=[], answer=GUEST_SEP.join(json.dumps(o.payload, ensure_ascii=False)[:2000] for o in outs)[:20000],
                                              handoff=False, latency_ms=int((time.perf_counter() - t0) * 1000)))


def handle(message_id: uuid.UUID, answer=bot.answer) -> None:
    row, contact, channel = _load(message_id)
    if row is None or row.status != "QUEUED":
        return
    body = row.body or {}
    text = body.get("text")
    reply_id = (body.get("reply") or {}).get("id")
    t0 = time.perf_counter()
    if guests_bot.is_tap(reply_id):  # Q9: los toques rsvp:* y enc:* siempre van al flujo del invitado (§4)
        outs = guests_bot.on_tap(str(row.tenant_id), contact.phone, reply_id)
        _guest_turn(row, message_id, outs, t0)
        guests_bot.send_all(outs, channel, contact, send)
        _set(message_id, status="DONE")
        return
    if row.mode == "HUMAN":  # guardarrail 5: el vendedor tomó la conversación
        _set(message_id, status="DONE")
        return
    comment = guests_bot.on_survey_comment(str(row.tenant_id), contact.phone, text) if text and not reply_id else None
    if comment:
        _guest_turn(row, message_id, comment, t0)
        guests_bot.send_all(comment, channel, contact, send)
        _set(message_id, status="DONE")
        return
    ctx = guests_bot.context(str(row.tenant_id), contact.phone) if text else None
    if ctx:  # Q9: el texto de un invitado de un evento vigente va al bot de invitados
        outs = guests_bot.on_text(str(row.tenant_id), contact.phone, text, ctx)
        _guest_turn(row, message_id, outs, t0)
        guests_bot.send_all(outs, channel, contact, send)
        _set(message_id, status="DONE")
        return
    if not text:
        outs, state, lead_id, handoff = [commercial.Out(UNSUPPORTED)], dict(contact.state or {}), contact.lead_id, False
    else:  # Sprint 10: bot comercial (Op §2.1-§2.3) sobre las herramientas del core-api; dudas con el RAG
        reply_id = (body.get("reply") or {}).get("id")
        outs, state, lead_id, handoff = commercial.respond(str(row.tenant_id), contact.phone, contact.name, text, reply_id,
                                                           dict(contact.state or {}), date.today(), answer=answer)
    with engine.begin() as conn:
        conn.execute(insert(bot_turns).values(id=uuid.uuid4(), tenant_id=row.tenant_id, message_id=message_id, model="politica-comercial",
                                              device="-", retrieved=[], answer="\n---\n".join(o.text for o in outs)[:20000],
                                              handoff=handoff, latency_ms=int((time.perf_counter() - t0) * 1000)))
        conn.execute(update(contacts).where(contacts.c.id == contact.id).values(
            state=state, lead_id=uuid.UUID(str(lead_id)) if lead_id else None, mode="HUMAN" if handoff else contact.mode))
    for out in outs:
        payload = outbound_payload(out)
        send(channel, contact, payload, kind=payload["type"])
    _set(message_id, status="DONE")


def process(queue, message_id: str, answer=bot.answer) -> None:
    mid = uuid.UUID(message_id)
    try:
        handle(mid, answer)
    except (core_client.SendBlocked, WindowClosed, TemplateNotApproved) as e:
        _set(mid, status="SKIPPED", last_error=f"{type(e).__name__}: {e}"[:500])
    except Exception as e:  # noqa: BLE001 · cualquier otra falla se reintenta y no se pierde el mensaje
        with engine.begin() as conn:
            attempts = conn.execute(update(messages).where(messages.c.id == mid).values(attempts=messages.c.attempts + 1,
                                                                                         last_error=f"{type(e).__name__}: {e}"[:500])
                                    .returning(messages.c.attempts)).scalar()
        if attempts is None:
            return
        if attempts >= MAX_ATTEMPTS:
            _set(mid, status="DEAD")
            queue.dead(message_id)
            log.error("mensaje %s a la cola de fallidos tras %s intentos", message_id, attempts)
        else:
            queue.push(message_id, delay=2 ** attempts)


def run_forever(queue, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            due = queue.pop_due()
        except Exception:  # noqa: BLE001 · Redis caído: se espera y se vuelve a intentar
            log.exception("no se pudo leer la cola")
            due = []
        for message_id in due:
            process(queue, message_id)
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
