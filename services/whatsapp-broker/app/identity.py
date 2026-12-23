"""Quién escribe por un canal de WhatsApp (P-38; DECISIONES 22/12/2026).

Meta identifica a cada persona con un teléfono, con un identificador propio del negocio (BSUID, `from_user_id`) o con los dos.
Quien adoptó un nombre de usuario puede llegar sin teléfono. Un contacto es una sola persona: en cuanto Meta junta su teléfono
con su identificador, los dos quedan en el mismo renglón, porque el RSVP y la encuesta se reconocen por el teléfono.
"""
import uuid
from datetime import datetime, timezone
from typing import NamedTuple

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import contacts, messages

# En `state`, lo que se sabe de la identidad de un contacto:
MOVED = "moved"  # desde cuándo se sabe que cambió de número; todavía no muestra el nuevo y `phone` es el viejo
MERGED = "merged"  # los contactos que se juntaron en este
# lo que falta avisar al core-api (worker.settle): {shown, previous_phones y lost: {teléfono: desde cuándo lo dejó}, merged_contacts, merged_leads}
PENDING = "pending"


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


def _state(contact, *drop: str, **values) -> dict:
    return {k: v for k, v in contact.state.items() if k not in drop} | {k: v for k, v in values.items() if v}


def _pending(*contacts_, **news) -> dict:
    """Lo que ya faltaba avisar de esos contactos más lo nuevo: varios cambios seguidos no se pisan."""
    out: dict = {}
    for pending in (*(c.state.get(PENDING, {}) for c in contacts_), news):
        for key, value in pending.items():
            if value:
                out[key] = {**value, **out.get(key, {})} if isinstance(value, dict) else list(dict.fromkeys([*out.get(key, []), *value]))
    return out


def _left(contact) -> dict:
    """{su número anterior: desde cuándo se sabe que lo dejó}"""
    return {contact.phone: contact.state.get(MOVED) or datetime.now(timezone.utc).isoformat()} if contact.phone else {}


def _merge(conn, keep, extra, user_id: str | None) -> None:
    """`extra` resultó ser la misma persona que `keep`: su conversación pasa a `keep`. Si los dos tenían lead, el core-api decide cuál
    sigue (él sabe cuál tiene propuesta o evento)."""
    both_leads = keep.lead_id and extra.lead_id and keep.lead_id != extra.lead_id
    pending = _pending(extra, keep, merged_contacts=[str(extra.id)], merged_leads=[str(extra.lead_id)] if both_leads else [],
                       previous_phones=_left(extra) if extra.phone != keep.phone else {})
    state = {**keep.state, **_state(extra, MOVED), PENDING: pending,
             MERGED: [*keep.state.get(MERGED, []), *extra.state.get(MERGED, []), str(extra.id)]}
    conn.execute(update(messages).where(messages.c.contact_id == extra.id).values(contact_id=keep.id))
    conn.execute(delete(contacts).where(contacts.c.id == extra.id))
    _set(conn, keep, wa_user_id=user_id, lead_id=keep.lead_id or extra.lead_id, name=keep.name or extra.name,
         state=state, mode="HUMAN" if "HUMAN" in (keep.mode, extra.mode) else "BOT",
         last_inbound_at=max(filter(None, (keep.last_inbound_at, extra.last_inbound_at)), default=None))


def current(conn, contact):
    """El renglón vigente de un contacto leído antes, bloqueado: mientras el bot contestaba, `_merge` pudo pasarlo a otro."""
    row = conn.execute(select(contacts).where(contacts.c.id == contact.id).with_for_update()).first()
    return row or conn.execute(select(contacts).where(contacts.c.channel_id == contact.channel_id, contacts.c.state[MERGED].contains([str(contact.id)]))
                               .with_for_update()).first()


def address_for(contact) -> str:
    """A dónde le manda el proveedor: su teléfono, o su identificador si no lo muestra o si Meta avisó que cambió de número."""
    if contact.wa_user_id and (contact.phone is None or contact.state.get(MOVED)):
        return contact.wa_user_id
    return contact.phone


def _moved(conn, contact) -> None:
    since = datetime.now(timezone.utc).isoformat()
    conn.execute(update(contacts).where(contacts.c.id == contact.id, ~contacts.c.state.has_key(MOVED)).values(state=contacts.c.state.concat({MOVED: since})))


def _show(conn, contact, sender: Sender) -> uuid.UUID:
    """Esa persona escribe desde `sender.phone`: si antes tenía otro número, el core-api lo cambia en su lead y en sus invitaciones."""
    previous = _left(contact) if contact.phone != sender.phone else {}
    _set(conn, contact, phone=sender.phone, wa_user_id=sender.user_id or contact.wa_user_id,
         state=_state(contact, MOVED, **{PENDING: _pending(contact, shown=[] if contact.phone == sender.phone else [sender.phone], previous_phones=previous)}))
    return contact.id


def _lose_number(conn, contact) -> None:
    """Su número ya es de otra persona: la conversación, el lead y las invitaciones se quedan con quien se fue."""
    _set(conn, contact, phone=None, state=_state(contact, MOVED, **{PENDING: _pending(contact, lost=_left(contact))}))


def release_number(conn, channel, phone: str, since: str | None) -> None:
    """El salón le va a escribir a `phone`, que conoce desde `since`. Si WhatsApp avisó antes que quien lo tenía cambió de número, ya es de
    otra persona: se le quita, como cuando su dueño nuevo escribe."""
    held = _one(conn, channel, contacts.c.phone == phone)
    if held and since and held.state.get(MOVED) and datetime.fromisoformat(held.state[MOVED]) < datetime.fromisoformat(since):
        _lose_number(conn, held)


def _chat_of(conn, channel, message_id: str | None):
    """El contacto al que se le mandó ese mensaje: el botón o la cita solo existen en ese chat."""
    if not message_id:
        return None
    return _one(conn, channel, contacts.c.id == select(messages.c.contact_id).where(
        messages.c.channel_id == channel.id, messages.c.direction == "OUT", messages.c.provider_message_id == message_id).scalar_subquery())


def find(conn, channel, sender: Sender, replies_to: str | None = None, wrote: bool = True) -> uuid.UUID | None:
    """El contacto de esa persona, con lo que este webhook enseñó de ella ya guardado; None si todavía no existe.
    `wrote`: lo escribió ella; el estado de un envío puede llegar tarde y no prueba de quién es hoy un número."""
    phone, user_id = sender.phone, sender.user_id
    by_phone = _one(conn, channel, contacts.c.phone == phone) if phone else None
    by_user = _one(conn, channel, contacts.c.wa_user_id == user_id) if user_id else None
    chat = _chat_of(conn, channel, replies_to) if by_phone is None and (by_user is None or by_user.phone is None) else None
    if by_user and not wrote and by_user.phone:  # el estado atrasado de un mensaje a su número anterior no la regresa a él
        return by_user.id
    if chat:
        renumbered = chat.wa_user_id not in (None, user_id)  # otro identificador: cambió de número y no llegó el aviso
        if by_user and by_user.id != chat.id:
            _merge(conn, chat, by_user, user_id)
        elif user_id:
            _set(conn, chat, wa_user_id=user_id)
        if phone:
            return _show(conn, _one(conn, channel, contacts.c.id == chat.id), sender)
        if renumbered:
            _moved(conn, chat)
        return chat.id
    if by_user and phone in (None, by_user.phone):
        if phone and by_user.state.get(MOVED):  # sigue en ese número
            _show(conn, by_user, sender)
        return by_user.id
    if by_phone and user_id and by_phone.wa_user_id not in (None, user_id) and (by_user or by_phone.state.get(MOVED)):
        if not wrote:
            return (by_user or by_phone).id
        _lose_number(conn, by_phone)
        by_phone = None
    if by_phone:
        if by_user:
            _merge(conn, by_phone, by_user, user_id)
        elif user_id:
            _set(conn, by_phone, wa_user_id=user_id)
        return by_phone.id
    return _show(conn, by_user, sender) if by_user else None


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
    if new and new.phone:  # ya había escrito desde su número nuevo
        _merge(conn, new, old, latest)
        return
    if new:
        _merge(conn, old, new, latest)
    else:
        _set(conn, old, wa_user_id=latest)
    if old.phone:  # Meta cambia el identificador cuando la persona cambia de número: el que se conoce ya no es suyo
        _moved(conn, old)


def address(contact) -> dict:
    """Cómo se nombra a ese contacto ante el core-api."""
    return {"phone": contact.phone} if contact.phone else {"contact_id": str(contact.id)}
