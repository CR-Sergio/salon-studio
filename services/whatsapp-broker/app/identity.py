"""Quién escribe por un canal de WhatsApp (P-38; DECISIONES 22/12/2026).

Meta identifica a cada persona con un teléfono, con un identificador propio del negocio (BSUID, `from_user_id`) o con los dos.
Quien adoptó un nombre de usuario puede llegar sin teléfono. Un contacto es una sola persona: en cuanto Meta junta su teléfono
con su identificador, los dos quedan en el mismo renglón, porque el RSVP y la encuesta se reconocen por el teléfono.
"""
import uuid
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import contacts, messages

MOVED = "moved"  # en `state`: cambió de número y todavía no muestra el nuevo


class Sender(NamedTuple):
    phone: str | None  # E.164
    user_id: str | None  # BSUID, p. ej. "MX.13491208655302741918"
    name: str | None = None


def lock(conn, channel) -> None:
    """Un webhook a la vez por canal: dos mensajes del mismo cliente nuevo no crean dos contactos."""
    conn.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(channel.id), 0))))


def _one(conn, channel, condition):
    return conn.execute(select(contacts).where(contacts.c.channel_id == channel.id, condition).with_for_update()).first()


def _set(conn, contact, **values) -> None:
    conn.execute(update(contacts).where(contacts.c.id == contact.id).values(**values))


def _merge(conn, keep, extra, user_id: str) -> None:
    """`extra` (sin teléfono) resultó ser la misma persona que `keep`: su conversación pasa a `keep`. Si los dos tenían lead sigue el
    de `keep`, que puede traer propuesta o evento; el otro se le avisa al core-api en el siguiente turno (`merged_lead`)."""
    state = {**keep.state, **extra.state}
    if keep.lead_id and extra.lead_id and keep.lead_id != extra.lead_id:
        state["merged_lead"] = str(extra.lead_id)
    conn.execute(update(messages).where(messages.c.contact_id == extra.id).values(contact_id=keep.id))
    conn.execute(delete(contacts).where(contacts.c.id == extra.id))
    _set(conn, keep, wa_user_id=user_id, lead_id=keep.lead_id or extra.lead_id, name=keep.name or extra.name,
         state=state, mode="HUMAN" if "HUMAN" in (keep.mode, extra.mode) else "BOT",
         last_inbound_at=max(filter(None, (keep.last_inbound_at, extra.last_inbound_at)), default=None))


def current(conn, contact):
    """El renglón vigente de un contacto leído antes, bloqueado: mientras el bot contestaba, `_merge` pudo pasarlo a otro."""
    row = conn.execute(select(contacts).where(contacts.c.id == contact.id).with_for_update()).first()
    if row is None and contact.wa_user_id:
        row = conn.execute(select(contacts).where(contacts.c.channel_id == contact.channel_id, contacts.c.wa_user_id == contact.wa_user_id)
                           .with_for_update()).first()
    return row


def address_for(contact) -> str:
    """A dónde le manda el proveedor: su teléfono, o su identificador si no lo muestra o si Meta avisó que cambió de número."""
    if contact.wa_user_id and (contact.phone is None or contact.state.get(MOVED)):
        return contact.wa_user_id
    return contact.phone


def _moved(conn, contact) -> None:
    conn.execute(update(contacts).where(contacts.c.id == contact.id).values(state=contacts.c.state.concat({MOVED: True})))


def _still_there(contact) -> dict:
    return {k: v for k, v in contact.state.items() if k != MOVED}


def find(conn, channel, sender: Sender, replies_to: str | None = None) -> uuid.UUID | None:
    """El contacto de esa persona, con lo que este webhook enseñó de ella ya guardado; None si todavía no existe."""
    by_phone = _one(conn, channel, contacts.c.phone == sender.phone) if sender.phone else None
    by_user = _one(conn, channel, contacts.c.wa_user_id == sender.user_id) if sender.user_id else None
    if sender.phone is None and replies_to and (by_user is None or by_user.phone is None):
        # contesta a un mensaje que se mandó a su teléfono: el botón o la cita solo existen en ese chat
        sent_to = select(messages.c.contact_id).where(messages.c.channel_id == channel.id, messages.c.direction == "OUT",
                                                      messages.c.provider_message_id == replies_to).scalar_subquery()
        by_phone = _one(conn, channel, contacts.c.id == sent_to)
        if by_phone and by_phone.wa_user_id not in (None, sender.user_id):  # otro identificador: cambió de número y no llegó el aviso
            _moved(conn, by_phone)
            by_phone = _one(conn, channel, contacts.c.id == by_phone.id)
    if by_phone and sender.phone and by_phone.state.get(MOVED):
        if sender.user_id == by_phone.wa_user_id:  # sigue en ese número
            _set(conn, by_phone, state=_still_there(by_phone))
        elif sender.user_id:  # el número ya es de otra persona: la conversación se queda con quien se fue
            _set(conn, by_phone, phone=None, state=_still_there(by_phone))
            by_phone = None
    if by_phone and by_user and by_phone.id != by_user.id:
        if by_user.phone is None:
            _merge(conn, by_phone, by_user, by_user.wa_user_id)
        else:  # cambió de número: el identificador se va con el nuevo
            _set(conn, by_user, wa_user_id=None)
            _set(conn, by_phone, wa_user_id=sender.user_id)
        return by_phone.id
    if by_phone:
        if sender.user_id and by_phone.wa_user_id != sender.user_id:
            _set(conn, by_phone, wa_user_id=sender.user_id)
        return by_phone.id
    if by_user and sender.phone and by_user.phone != sender.phone:
        if by_user.phone is None:
            _set(conn, by_user, phone=sender.phone)
        else:
            _set(conn, by_user, wa_user_id=None)
            return None
    return by_user.id if by_user else None


def contact_for(conn, channel, sender: Sender, now: datetime, replies_to: str | None = None) -> uuid.UUID:
    """El contacto de quien acaba de escribir; lo crea si es nuevo."""
    contact_id = find(conn, channel, sender, replies_to)
    if contact_id:
        conn.execute(update(contacts).where(contacts.c.id == contact_id).values(last_inbound_at=now))
        return contact_id
    new = dict(id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, phone=sender.phone, wa_user_id=sender.user_id,
               name=sender.name, last_inbound_at=now)
    if sender.phone is None:
        return conn.execute(insert(contacts).values(**new).returning(contacts.c.id)).scalar()
    return conn.execute(pg_insert(contacts).values(**new).on_conflict_do_update(  # un envío del portal pudo crearlo en este instante
        constraint="uq_wa_contacts_channel_phone", set_={"last_inbound_at": now, "wa_user_id": sender.user_id}).returning(contacts.c.id)).scalar()


def rename(conn, channel, previous: str, latest: str) -> None:
    old, new = (_one(conn, channel, contacts.c.wa_user_id == uid) for uid in (previous, latest))
    if old is None:
        return
    if new is None:
        _set(conn, old, wa_user_id=latest)
    elif new.phone is None:  # ya había escrito con el identificador nuevo
        _merge(conn, old, new, latest)
    elif old.phone is None:  # y ya mostró su teléfono
        _merge(conn, new, old, latest)
        return
    else:
        return
    if old.phone:  # Meta cambia el identificador cuando la persona cambia de número: el que se conoce ya no es suyo
        _moved(conn, old)


def address(contact) -> dict:
    """Cómo se nombra a ese contacto ante el core-api."""
    return {"phone": contact.phone} if contact.phone else {"contact_id": str(contact.id)}
