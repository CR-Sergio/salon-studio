"""Bot de invitados · WHATSAPP_INVITADOS (SPRINT11_DISENO §4, Op §2.4, §2.5, §3.3; mockups C02-C04).

El broker no sabe del RSVP: los toques `rsvp:*` van al core-api (dueño de GUESTS e INVITATIONS) y se envía lo que contesta.
El texto libre pasa por `guest_notes.classify` (Q8): QUESTION va a las dudas (RAG del evento y su recinto, P-44);
ALLERGY y HIGH_CHAIR se guardan con /guests/notes y el bot contesta lo que guardó; OTHER recibe la respuesta de Q27.
Qué bot contesta (Q9): los toques rsvp:* siempre aquí; el texto, si el número es invitado de un evento vigente.
"""
import logging
import re
import uuid
from typing import NamedTuple

import httpx
from sqlalchemy import select

from app import bot, commercial, core_client, guest_notes, llm, rag
from app.db import engine, messages

log = logging.getLogger("broker.guests_bot")
SURVEY_TAP = "enc:"  # C05
SALES = re.compile(r"\b(?:cotizar(?:me|nos)?|cot[ií]z[ae](?:me|nos)?|apartar)\b", re.IGNORECASE)
OTHER_TEXT = "¡Gracias! Si tienes una duda del evento, escríbela aquí."  # Q27 (MrM 21/11/2026)
NO_DATA = "No tengo ese dato. Escríbele a los anfitriones o al salón."
OWN_TABLE = re.compile(r"\b(?:mi mesa|(?:qu[eé]|cu[aá]l(?:es)?) mesa|mesa (?:me )?(?:toca|tengo|corresponde|asignada))\b", re.IGNORECASE)


class GuestOut(NamedTuple):
    payload: dict  # formato de Meta
    kind: str  # text | interactive | image | location
    guest: dict  # lo que pide authorize-send con kind = GUESTS: {invitation_id, purpose, qr_code_hash?}


def is_tap(reply_id: str | None) -> bool:
    return bool(reply_id) and reply_id.startswith(("rsvp:", SURVEY_TAP))


def classifier_llm():
    """El modelo de "Procesamiento IA" (P-40); se reemplaza en las pruebas."""
    return llm.provider()


def context(tenant_id: str, phone: str) -> dict | None:
    """Invitado, evento, datos y recinto (Q9: el evento vigente más próximo). None si no es invitado."""
    r = core_client.guests("context", tenant_id, phone=phone)
    r.raise_for_status()
    data = r.json()
    return data if data.get("guest") and data.get("invitation_id") else None  # sin invitación no es invitado todavía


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
    return [GuestOut(*_payload(data["message"]), {"survey_id": data["survey_id"], "purpose": "ANSWER"})]


def _open_survey(contact_id: uuid.UUID) -> str | None:
    """La encuesta que el contacto está contestando: solo si lo último que le escribió el salón fue de ella."""
    with engine.connect() as conn:
        body = conn.execute(select(messages.c.body).where(messages.c.contact_id == contact_id, messages.c.direction == "OUT")
                            .order_by(messages.c.created_at.desc()).limit(1)).scalar()
    return (body or {}).get("survey_id")


def on_survey_comment(contact, text: str) -> list[GuestOut] | None:
    """C05 · el texto que contesta a la encuesta es su comentario, también si un vendedor tomó la conversación. None si no
    toca o si pide cotizar o a una persona: sigue la ruta de Q9."""
    survey_id = _open_survey(contact.id)
    if survey_id is None or commercial.ASESOR.search(text) or SALES.search(text):
        return None
    r = core_client.surveys("comment", str(contact.tenant_id), phone=contact.phone, survey_id=survey_id, text=text)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return _survey_out(r.json())


def on_tap(tenant_id: str, phone: str, reply_id: str) -> list[GuestOut]:
    if reply_id.startswith(SURVEY_TAP):
        r = core_client.surveys("tap", tenant_id, phone=phone, tap=reply_id)
        if r.status_code in (404, 422):  # de otro teléfono, de un evento sin cerrar o ya borrado (P-45)
            log.warning("toque de encuesta rechazado por el core-api (%s)", r.status_code)
            return []
        r.raise_for_status()
        return _survey_out(r.json())
    r = core_client.guests("rsvp", tenant_id, phone=phone, tap=reply_id)
    if r.status_code in (404, 422):  # botón ajeno o alterado: no hay nada que contestar ni que reintentar
        log.warning("toque de RSVP rechazado por el core-api (%s)", r.status_code)
        return []
    r.raise_for_status()
    data = r.json()
    outs = []
    for m in data["messages"]:
        payload, kind = _payload(m)
        if kind in ("image", "location"):
            guest = {"invitation_id": data["invitation_id"], "purpose": "PASS", "qr_code_hash": data.get("qr_code_hash")}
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


def on_text(tenant_id: str, phone: str, text: str, ctx: dict, answer=None) -> list[GuestOut]:
    inv = ctx["invitation_id"]
    if OWN_TABLE.search(text):
        return [_text(table_answer(ctx), inv)]
    model = classifier_llm()
    c = guest_notes.classify(text, model, busy=model is not None and core_client.gpu_busy())
    if c.kind == guest_notes.NoteKind.QUESTION:
        scope = rag.Scope(event_id=ctx["event"]["id"], location_id=ctx["location"]["id"])
        a = (answer or bot.answer)(tenant_id, text, scope=scope)
        return [_text(NO_DATA if a.handoff else a.text, inv)]
    if c.kind in (guest_notes.NoteKind.ALLERGY, guest_notes.NoteKind.HIGH_CHAIR):
        r = core_client.guests("notes", tenant_id, phone=phone, kind=c.kind.value, detail=c.detail)
        r.raise_for_status()
        return [_text(guest_notes.reply(r.json()["saved"]), inv)]
    return [_text(OTHER_TEXT, inv)]


def send_all(outs: list[GuestOut], channel, contact, send) -> None:
    for o in outs:
        send(channel, contact, o.payload, kind=o.kind, module="GUESTS", guest=o.guest)


def is_network_error(e: Exception) -> bool:
    return isinstance(e, httpx.HTTPError)
