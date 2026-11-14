"""Procesa los mensajes que entraron: bot (si la conversación no la tomó un humano) y respuesta por el proveedor.

Fallas: 5 intentos con espera creciente (2, 4, 8, 16 s) y luego la cola de fallidos (status DEAD), visible en
/plataforma. Lo que el core-api no autoriza (módulo apagado o límite del plan) no se reintenta: SKIPPED.
"""
import logging
import threading
import time
import uuid

from sqlalchemy import insert, select, update

from app import bot, core_client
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


def handle(message_id: uuid.UUID, answer=bot.answer) -> None:
    row, contact, channel = _load(message_id)
    if row is None or row.status != "QUEUED":
        return
    if row.mode == "HUMAN":  # guardarrail 5: el vendedor tomó la conversación
        _set(message_id, status="DONE")
        return
    text = (row.body or {}).get("text")
    if not text:
        reply = bot.Answer(UNSUPPORTED, "-", "-", False, [], 0)
    else:
        reply = answer(str(row.tenant_id), text)
    with engine.begin() as conn:
        conn.execute(insert(bot_turns).values(id=uuid.uuid4(), tenant_id=row.tenant_id, message_id=message_id, model=reply.model,
                                              device=reply.device, retrieved=reply.retrieved, answer=reply.text,
                                              handoff=reply.handoff, latency_ms=reply.latency_ms))
    send(channel, contact, {"type": "text", "text": {"body": reply.text}})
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
