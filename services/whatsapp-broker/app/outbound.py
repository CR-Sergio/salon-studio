"""Sprint 10: envíos que pide el portal (trabajos firmados del core-api en /internal/jobs).

SEND_TEXT (A03 el vendedor escribe; P-43 acceso del anfitrión, con plantilla fuera de la ventana), SEND_IMAGE (A05 render
con la leyenda de IA) y SEND_DOCUMENT (A06 cotización en PDF). Mismo `providers.send`: ventana de 24 h, plantillas
aprobadas y consumo contra el límite del plan.
"""
import logging
import uuid
from contextlib import contextmanager

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app import config, core_client, guests_bot, identity
from app.db import channels, contacts, engine, messages
from app.providers import PROVIDERS, TemplateNotApproved, WindowClosed, require_template, send, window_open

CHANNEL_ORDER = {"META_CLOUD": 0, "SIMULATOR": 1}
log = logging.getLogger("broker.outbound")


def _channel(tenant_id: str):
    with engine.connect() as conn:
        rows = conn.execute(select(channels).where(channels.c.tenant_id == uuid.UUID(tenant_id), channels.c.enabled.is_(True))).all()
    rows = [r for r in rows if r.provider != "SIMULATOR" or config.WHATSAPP_SIMULATOR]
    if not rows:
        raise HTTPException(409, {"code": "NO_CHANNEL", "message": "El salón no tiene un número de WhatsApp activo"})
    return sorted(rows, key=lambda r: CHANNEL_ORDER.get(r.provider, 9))[0]


def _contact(channel, who: dict, lead_id: str | None = None):
    """El contacto de `{phone, phone_since}` (se crea si no existe) o de `{contact_id}`, el cliente que Meta entrega sin teléfono."""
    phone = who.get("phone")
    if not phone:
        with engine.connect() as conn:
            found = conn.execute(select(contacts).where(contacts.c.id == uuid.UUID(who["contact_id"]), contacts.c.channel_id == channel.id)
                                 ).first() if who.get("contact_id") else None
        if found is None:
            raise HTTPException(409, {"code": "NO_PHONE", "message": "Este cliente no tiene teléfono ni una conversación en el número de WhatsApp activo"})
        return found
    with engine.begin() as conn:
        identity.lock(conn, channel)
        identity.release_number(conn, channel, phone, who.get("phone_since"))
        stmt = pg_insert(contacts).values(id=uuid.uuid4(), tenant_id=channel.tenant_id, channel_id=channel.id, phone=phone,
                                          lead_id=uuid.UUID(lead_id) if lead_id else None)
        cid = conn.execute(stmt.on_conflict_do_update(constraint="uq_wa_contacts_channel_phone",
                                                      # no pisa el lead_id de un contacto que ya es de otro lead (security-review 20/11/2026)
                                                      set_={"lead_id": func.coalesce(contacts.c.lead_id, stmt.excluded.lead_id)})
                           .returning(contacts.c.id)).scalar()
        return conn.execute(select(contacts).where(contacts.c.id == cid)).one()


def _payload(job: dict, channel, contact) -> tuple[dict, str]:
    action = job.get("action")
    if action == "SEND_TEXT":
        text = str(job["text"])[:4096]
        if not window_open(contact) and job.get("template"):
            return ({"type": "template", "template": {"name": job["template"], "language": {"code": "es_MX"},
                                                      "components": [{"type": "body", "parameters": [{"type": "text", "text": text[:1000]}]}]}},
                    "template")
        return {"type": "text", "text": {"body": text}}, "text"
    if action == "SEND_IMAGE":
        return {"type": "image", "image": {"link": str(job["url"]), "caption": str(job.get("caption", ""))[:1024]}}, "image"
    if action == "SEND_DOCUMENT":
        doc = {"filename": str(job["filename"])[:200], "caption": str(job.get("caption", ""))[:1024]}
        if channel.provider == "META_CLOUD":  # Meta: se sube el PDF a /media y se manda por id
            pdf = core_client._post("quotation-pdf", {"tenant_id": job["tenant_id"], "quotation_id": job["quotation_id"]})
            pdf.raise_for_status()
            doc["id"] = PROVIDERS["META_CLOUD"].upload(channel, pdf.content, doc["filename"], "application/pdf")
        return {"type": "document", "document": doc}, "document"
    raise HTTPException(422, "Acción desconocida")


def _agent(job: dict) -> str | None:
    """Envíos del portal (A03/A05/A06): el vendedor que lo mandó; sin él, el mensaje es del bot."""
    if not job.get("agent_user_id"):
        return None
    try:
        return str(uuid.UUID(str(job["agent_user_id"])))
    except ValueError:
        raise HTTPException(422, "agent_user_id inválido")


@contextmanager
def _as_http():
    """Lo que el portal debe ver de un envío rechazado: ventana, plantilla, cupo o módulo."""
    try:
        yield
    except WindowClosed:
        raise HTTPException(409, {"code": "WINDOW_CLOSED", "message": "Pasaron más de 24 h desde el último mensaje del cliente: "
                                                                      "solo se pueden mandar plantillas aprobadas"})
    except TemplateNotApproved as e:
        raise HTTPException(409, {"code": "TEMPLATE_NOT_APPROVED", "message": f"La plantilla «{e}» no está aprobada en Meta"})
    except core_client.SendBlocked as e:
        code = str(e)
        raise HTTPException(429 if code == "QUOTA_EXCEEDED" else 403,
                            {"code": code, "message": "Llegaste al límite de mensajes de WhatsApp de tu plan" if code == "QUOTA_EXCEEDED"
                             else e.message or "WhatsApp no está disponible para este envío"})


def run(job: dict) -> dict:
    channel = _channel(job["tenant_id"])
    contact = _contact(channel, job, job.get("lead_id"))
    payload, kind = _payload(job, channel, contact)
    with _as_http():
        mid = send(channel, contact, payload, kind=kind, agent_user_id=_agent(job))
    return {"ok": True, "message_id": str(mid), "provider": channel.provider}


def pass_template(image: dict) -> dict:
    """Plantilla `pase_listo` (UTILITY): la imagen del pase en el encabezado y su leyenda en el cuerpo. El texto vive en Meta."""
    return {"type": "template", "template": {"name": "pase_listo", "language": {"code": "es_MX"}, "components": [
        {"type": "header", "parameters": [{"type": "image", "image": {"link": image["link"]}}]},
        {"type": "body", "parameters": [{"type": "text", "text": image.get("caption", "")[:1000]}]}]}}


def send_guest_pass(job: dict) -> dict:
    """Q25 (MrM 22/11/2026): el salón confirmó a mano en B03 y el pase sale por WhatsApp. Con la ventana de 24 h abierta,
    igual que con el toque (imagen y ubicación); fuera de ella, la plantilla pase_listo con la imagen. Cada mensaje pasa
    por authorize-send con purpose PASS (pase vigente, cupo y la marca de pase enviado de B01)."""
    channel = _channel(job["tenant_id"])
    contact = _contact(channel, job)
    guest = {"invitation_id": str(job["invitation_id"]), "purpose": "PASS", **guests_bot.pass_of(job)}
    outs = [guests_bot._payload(m) for m in job.get("messages", [])]
    if not window_open(contact):
        outs = [(pass_template(p["image"]), "template") for p, kind in outs if kind == "image"]
    with _as_http():
        for payload, kind in outs:
            try:
                send(channel, contact, payload, kind=kind, module="GUESTS", guest=guest)
            except (httpx.HTTPError, core_client.SendBlocked) as e:
                if kind != "location":
                    raise
                log.warning("el pase salió sin su ubicación: %s", type(e).__name__)
    return {"ok": True}


# ---------- Sprint 11 · invitaciones masivas (SPRINT11_DISENO §6.3, C02) ----------
def _dmy(iso: str | None) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else "Sin fecha límite"


def invitation_template(item: dict) -> dict:
    """Plantilla `invitacion_evento`: anfitriones, tipo de evento, fecha, recinto, fecha límite y pases asignados (Q5), con
    los dos botones de respuesta rápida con payload dinámico (toque 1). El texto de la plantilla vive en Meta."""
    v, inv = item["vars"], item["invitation_id"]
    params = [v["hosts"], v.get("event_type") or v.get("title", ""), _dmy(v["event_date"]), v["location"], _dmy(v.get("rsvp_deadline")),
              str(v["party_size"])]
    buttons = [{"type": "button", "sub_type": "quick_reply", "index": str(i), "parameters": [{"type": "payload", "payload": f"rsvp:{verb}:{inv}"}]}
               for i, verb in enumerate(("si", "no"))]
    return {"type": "template", "template": {"name": "invitacion_evento", "language": {"code": "es_MX"}, "components": [
        {"type": "body", "parameters": [{"type": "text", "text": str(p)[:1000]} for p in params]}, *buttons]}}


def _delivery(tenant_id: str, invitation_id: str, status: str, provider_message_id: str | None = None) -> None:
    core_client.guests(f"invitations/{invitation_id}/delivery", tenant_id, status=status, provider_message_id=provider_message_id).raise_for_status()


def check_invitations(job: dict) -> None:
    """Antes del 202: sin número activo o sin la plantilla aprobada no sale ninguna, y el portal tiene que decirlo."""
    channel = _channel(job["tenant_id"])
    with _as_http():
        require_template(channel, "invitacion_evento", "es_MX")


def send_guest_invitations(job: dict) -> None:
    """Uno por uno, cada uno por `providers.send` (plantilla aprobada + authorize-send, que escribe sent_at bajo candado, R3b).
    Lo que el core-api no autoriza (evento cerrado, cupo) queda sin enviar y sin sent_at. Si el proveedor falla, DEAD
    borra sent_at y "Enviar invitaciones" lo vuelve a intentar. shortcut: sin reintentos automáticos por fila."""
    tenant_id = job["tenant_id"]
    try:
        channel = _channel(tenant_id)
    except HTTPException:  # sin número activo: nada salió y nada tiene sent_at; el siguiente envío lo reintenta
        log.warning("lote de invitaciones sin canal de WhatsApp activo")
        return
    for item in job.get("items", []):
        contact = _contact(channel, item)
        guest = {"invitation_id": item["invitation_id"], "purpose": "INVITATION"}
        try:
            mid = send(channel, contact, invitation_template(item), kind="template", module="GUESTS", guest=guest)
        except (core_client.SendBlocked, TemplateNotApproved, WindowClosed) as e:
            log.warning("invitación %s sin enviar: %s", item["invitation_id"], type(e).__name__)
            continue
        except Exception as e:  # noqa: BLE001 · falla del proveedor: la fila queda para el siguiente envío
            log.warning("invitación %s DEAD: %s", item["invitation_id"], type(e).__name__)
            _delivery(tenant_id, item["invitation_id"], "DEAD")
            continue
        with engine.connect() as conn:
            pid = conn.execute(select(messages.c.provider_message_id).where(messages.c.id == mid)).scalar()
        _delivery(tenant_id, item["invitation_id"], "SENT", pid)


# ---------- Sprint 11b · aviso de cancelación (P-42) y encuesta (C05) ----------
def _template(name: str, params: list, payloads: tuple[str, ...] = ()) -> dict:
    return {"type": "template", "template": {"name": name, "language": {"code": "es_MX"}, "components": [
        {"type": "body", "parameters": [{"type": "text", "text": str(p)[:1000]} for p in params]},
        *({"type": "button", "sub_type": "quick_reply", "index": str(i), "parameters": [{"type": "payload", "payload": p}]}
          for i, p in enumerate(payloads))]}}


def cancel_template(v: dict) -> dict:
    """Plantilla `aviso_cancelacion`: nombre, evento, fecha, recinto y la frase final (reembolso o a quién escribir)."""
    return _template("aviso_cancelacion", [v["name"], v["event"], _dmy(v["event_date"]), v["location"], v["detail"]])


def survey_template(survey_id: str, v: dict) -> dict:
    """Plantilla `encuesta_evento` con la primera pregunta y sus 3 botones (forma B, Q28)."""
    return _template("encuesta_evento", [v["name"], v["event"], v["location"]], tuple(f"enc:{survey_id}:salon:{x}" for x in ("5", "4", "bajo")))


def send_host_cancel_notice(job: dict) -> str | None:
    """El anfitrión va por el módulo comercial, como su acceso (P-43). Regresa por qué no salió, para que el portal lo diga."""
    host = job["host"]
    try:
        channel = _channel(job["tenant_id"])
        with _as_http():
            send(channel, _contact(channel, host, host.get("lead_id")), cancel_template(host["vars"]), kind="template")
    except HTTPException as e:
        return e.detail.get("code", "NOT_SENT") if isinstance(e.detail, dict) else "NOT_SENT"
    except Exception as e:  # noqa: BLE001 · falla del proveedor: la cancelación ya quedó guardada
        log.warning("aviso de cancelación al anfitrión sin enviar: %s", type(e).__name__)
        return "PROVIDER_ERROR"
    return None


def _send_outgoing(item: dict, key: str, purpose: str, payload: dict) -> None:
    """Un mensaje del tick (core-api app/outgoing.py). authorize-send escribe sent_at una sola vez; si el proveedor falla,
    `send` avisa y el core-api lo vuelve a dar más tarde."""
    tenant_id, row_id = item["tenant_id"], item[key]
    try:
        channel = _channel(tenant_id)
    except HTTPException:
        log.warning("%s %s sin canal de WhatsApp activo", purpose, row_id)
        return
    try:
        send(channel, _contact(channel, item), payload, kind="template", module="GUESTS", guest={key: row_id, "purpose": purpose})
    except Exception as e:  # noqa: BLE001 · uno que no sale no detiene a los demás
        log.warning("%s %s sin enviar: %s", purpose, row_id, type(e).__name__)


def send_guest_cancel_notice(item: dict) -> None:
    _send_outgoing(item, "notice_id", "CANCEL_NOTICE", cancel_template(item["vars"]))


def send_survey(item: dict) -> None:
    _send_outgoing(item, "survey_id", "SURVEY", survey_template(item["survey_id"], item["vars"]))
