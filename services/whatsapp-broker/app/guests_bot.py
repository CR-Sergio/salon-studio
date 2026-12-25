"""Bot de invitados · WHATSAPP_INVITADOS (SPRINT11_DISENO §4, Op §2.4, §2.5, §3.3; mockups C02-C04).

El broker no sabe del RSVP: los toques `rsvp:*` van al core-api (dueño de GUESTS e INVITATIONS) y se envía lo que contesta.
El texto libre pasa por `guest_notes.classify` (Q8): QUESTION va a las dudas (RAG del evento y su recinto, P-44);
ALLERGY y HIGH_CHAIR se guardan con /guests/notes y el bot contesta lo que guardó (`guest_notes.also`: una alergia se guarda
aunque venga con otra cosa, y se contestan las dos); OTHER recibe la respuesta de Q27.
Qué bot contesta (Q9): los toques rsvp:* siempre aquí; el texto, si el número es invitado de un evento vigente.
"""
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import httpx
from sqlalchemy import select

from app import bot, core_client, guest_notes, llm, rag, survey_text
from app.db import engine, messages
from app.identity import address

log = logging.getLogger("broker.guests_bot")
SURVEY_TAP = "enc:"  # C05
COMMENT_WINDOW = timedelta(hours=24)
OTHER_TEXT = "¡Gracias! Si tienes una duda del evento, escríbela aquí."  # Q27 (MrM 21/11/2026)
CANCELLED_TEXT = ("Te confirmamos que se canceló {event}. Si tienes dudas, contacta a los anfitriones. "
                  "Si quieres cotizar tu propio evento, escribe «cotizar».")
NO_DATA = "No tengo ese dato. Escríbele a los anfitriones o al salón."
OWN_TABLE = re.compile(r"\b(?:mi mesa|(?:qu[eé]|cu[aá]l(?:es)?) mesa|mesa (?:me )?(?:toca|tengo|corresponde|asignada))\b", re.IGNORECASE)


def pass_of(data: dict) -> dict:
    """Lo que dice de su pase el core-api: el hash vigente y la mesa y los pases que lleva dibujados."""
    return {k: data[k] for k in ("qr_code_hash", "pass_table", "pass_party_size") if k in data}


class GuestOut(NamedTuple):
    payload: dict  # formato de Meta
    kind: str  # text | interactive | image | location
    guest: dict  # lo que pide authorize-send con kind = GUESTS: {invitation_id, purpose, qr_code_hash?}


def is_tap(reply_id: str | None) -> bool:
    return bool(reply_id) and reply_id.startswith(("rsvp:", SURVEY_TAP))


def classifier_llm():
    """El modelo de "Procesamiento IA" (P-40); se reemplaza en las pruebas."""
    return llm.provider()


def lookup(contact) -> tuple[dict | None, dict | None]:
    """(evento vigente más próximo con su invitado, datos y recinto (Q9); evento cancelado al que estaba invitado)."""
    r = core_client.guests("context", str(contact.tenant_id), **address(contact))
    r.raise_for_status()
    data = r.json()
    current = data if data.get("guest") and data.get("invitation_id") else None  # sin invitación no es invitado todavía
    return current, data.get("cancelled")


def on_cancelled(text: str, cancelled: dict) -> list[GuestOut] | None:
    """MrM 22/12/2026: respuesta corta, sin crear un prospecto. None si pide algo de ventas o a una persona."""
    if survey_text.wants_sales(text):
        return None
    return [_text(CANCELLED_TEXT.format(event=cancelled["event"]), cancelled["invitation_id"])]


def _payload(m: dict) -> tuple[dict, str]:
    if "image" in m:
        return {"type": "image", "image": {"link": m["image"]["url"], "caption": m["image"].get("caption", "")[:1024]}}, "image"
    if "location" in m:
        return {"type": "location", "location": m["location"]}, "location"
    if m.get("buttons"):  # Q4: botones de respuesta (≤ 3, títulos ≤ 20), nunca lista
        buttons = [{"type": "reply", "reply": {"id": b["id"], "title": b["title"][:20]}} for b in m["buttons"][:3]]
        return {"type": "interactive", "interactive": {"type": "button", "body": {"text": m["text"][:1024]},
                                                       "action": {"buttons": buttons}}}, "interactive"
    return {"type": "text", "text": {"body": m["text"]}}, "text"


def _survey_out(data: dict) -> list[GuestOut]:
    if data["message"] is None:  # se sumó a un comentario que ya se agradeció
        return []
    return [GuestOut(*_payload(data["message"]), {"survey_id": data["survey_id"], "purpose": "ANSWER", "phase": data["phase"]})]


def _open_survey(contact_id: uuid.UUID) -> tuple[str, survey_text.Phase] | None:
    """(encuesta, fase) si lo último que el salón le escribió a ese contacto fue de ella, hace menos de 24 h."""
    with engine.connect() as conn:
        last = conn.execute(select(messages.c.body, messages.c.created_at).where(messages.c.contact_id == contact_id, messages.c.direction == "OUT")
                            .order_by(messages.c.created_at.desc()).limit(1)).first()
    if last is None or not last.body.get("survey_id") or datetime.now(timezone.utc) - last.created_at > COMMENT_WINDOW:
        return None
    return last.body["survey_id"], last.body["survey_phase"]


def on_survey_comment(contact, text: str) -> list[GuestOut] | None:
    """C05 · el texto que contesta a la encuesta es su comentario, también si un vendedor tomó la conversación después de
    que se lo pidieron. None si sigue la ruta de siempre (Q9)."""
    survey = _open_survey(contact.id)
    if survey is None or not survey_text.is_comment(text, survey[1], contact.mode == "HUMAN"):
        return None
    if survey_text.for_current_event(text) and lookup(contact)[0]:
        return None
    r = core_client.surveys("comment", str(contact.tenant_id), **address(contact), survey_id=survey[0], text=text)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return _survey_out(r.json())


def on_survey_media(contact, reply: str) -> list[GuestOut] | None:
    """Quien contesta la encuesta con un audio o una foto sigue en ella. None si no hay encuesta abierta."""
    survey = _open_survey(contact.id)
    return survey and [GuestOut(*_payload({"text": reply}), {"survey_id": survey[0], "purpose": "ANSWER", "phase": survey[1]})]


def _other_number(r: httpx.Response) -> dict | None:
    """La invitación existe, pero se volvió a importar con otro número: se le explica a quien toca la anterior."""
    detail = r.json().get("detail") if r.status_code == 404 else None
    return detail if isinstance(detail, dict) and detail.get("code") == "OTHER_NUMBER" else None


def on_tap(tenant_id: str, contact, reply_id: str) -> list[GuestOut]:
    if reply_id.startswith(SURVEY_TAP):
        r = core_client.surveys("tap", tenant_id, **address(contact), tap=reply_id)
        if r.status_code in (404, 422):  # de otro teléfono, de un evento sin cerrar o ya borrado (P-45)
            log.warning("toque de encuesta rechazado por el core-api (%s)", r.status_code)
            return []
        r.raise_for_status()
        return _survey_out(r.json())
    r = core_client.guests("rsvp", tenant_id, **address(contact), tap=reply_id)
    if (other := _other_number(r)):
        return [_text(other["message"], other["invitation_id"])]
    if r.status_code in (404, 422):  # botón ajeno o alterado: no hay nada que contestar ni que reintentar
        log.warning("toque de RSVP rechazado por el core-api (%s)", r.status_code)
        return []
    r.raise_for_status()
    data = r.json()
    outs = []
    for m in data["messages"]:
        payload, kind = _payload(m)
        if kind in ("image", "location"):
            guest = {"invitation_id": data["invitation_id"], "purpose": "PASS", **pass_of(data)}
        else:
            guest = {"invitation_id": data["invitation_id"], "purpose": "DISHES" if m.get("buttons") else "ANSWER"}
        outs.append(GuestOut(payload, kind, guest))
    return outs


def table_answer(ctx: dict) -> str:
    """Criterio del Sprint 11: la mesa sale de GUESTS.table_id, sin LLM."""
    number = ctx["guest"].get("table_number")
    return f"Te toca la mesa {number}." if number else "Aún no tienes mesa asignada."


def _text(text: str, invitation_id: str | None) -> GuestOut:
    return GuestOut({"type": "text", "text": {"body": text}}, "text", {"invitation_id": invitation_id, "purpose": "ANSWER"})


def on_media(reply: str, invitation_id: str) -> list[GuestOut]:
    return [_text(reply, invitation_id)]


def on_text(tenant_id: str, sender: dict, text: str, ctx: dict, answer=None) -> list[GuestOut]:
    inv = ctx["invitation_id"]
    allergy, chair = guest_notes.also(text)
    own_table = bool(OWN_TABLE.search(text))
    if own_table and not allergy:
        return [_text(table_answer(ctx), inv)]
    model = classifier_llm()
    c = guest_notes.classify(text, model, busy=model is not None and core_client.gpu_busy())
    if c.kind == guest_notes.NoteKind.ALLERGY:
        allergy = c.detail
    notes = []  # la alergia al final: repetir la silla en un reintento no duplica nada
    if chair or c.kind == guest_notes.NoteKind.HIGH_CHAIR:
        notes.append((guest_notes.NoteKind.HIGH_CHAIR, "silla para bebé"))
    if allergy:
        notes.append((guest_notes.NoteKind.ALLERGY, allergy))
    saved = []
    for kind, detail in notes:
        r = core_client.guests("notes", tenant_id, **sender, kind=kind.value, detail=detail)
        r.raise_for_status()
        saved.insert(0, r.json()["saved"])
    outs = [_text(guest_notes.reply("; ".join(saved)), inv)] if saved else []
    if own_table:
        outs.append(_text(table_answer(ctx), inv))
    elif c.kind == guest_notes.NoteKind.QUESTION or (saved and "?" in text):
        scope = rag.Scope(event_id=ctx["event"]["id"], location_id=ctx["location"]["id"])
        try:
            a = (answer or bot.answer)(tenant_id, text, scope=scope)
        except Exception as e:  # noqa: BLE001
            if not saved:
                raise
            log.warning("la duda que venía con una nota no se pudo contestar (%s)", type(e).__name__)  # reintentar repetiría la alergia
            outs.append(_text(NO_DATA, inv))
        else:
            outs.append(_text(NO_DATA if a.handoff else a.text, inv))
    return outs or [_text(OTHER_TEXT, inv)]


def is_network_error(e: Exception) -> bool:
    return isinstance(e, httpx.HTTPError)
