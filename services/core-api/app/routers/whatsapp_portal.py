"""Sprint 10 (PLAN_FASE3 §3, §6 y §10): envíos que pide el portal y conversación del lead.

- A05 "Enviar por WhatsApp": el render como imagen, con la leyenda "Representación ilustrativa generada con IA".
- A06 "Enviar por WhatsApp": la cotización en PDF como documento, con el enlace firmado de B04.
- A03 pestaña "Conversación": mensajes, "Tomar conversación" / "Devolver al bot" y el vendedor escribiendo.
Cada envío es un trabajo firmado al broker, que cuenta en el consumo y respeta la ventana de 24 h.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import modules, proposals, storage
from app.activity import HOST_RESET, log, phone_captured_at
from app.db import get_db
from app.hosts import (account_to_confirm, create_host_access, host_of, leads_sharing, lock_host, new_invite, owns_host_account, reset_email,
                       reset_host_access, resettable_account)
from app.models import AIRenderCache, Event, EventStatus, HostInvite, Lead, LeadActivity, LeadStage, Module, Quotation, QuotationStatus, Tenant, User, WaChannel, WaContact, WaMessage
from app.routers.bot_tools import _actor
from app.routers.business_rules import expire_due_quotations
from app.routers.leads import _editable, latest_events
from app.routers.quotations import _reject_past_date, quotation_pdf
from app.routers.whatsapp import _signed_post, _tenant, mask_phone, signed_body
from app.schemas import PlainText
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/whatsapp", tags=["WhatsApp"])
internal = APIRouter(prefix="/api/v1/internal/whatsapp", include_in_schema=False)
AI_CAPTION = "Representación ilustrativa generada con IA"  # MrM 14/11/2026: en el texto de cada render enviado
whatsapp_module = modules.require_module(Module.WHATSAPP_COMERCIAL)


def send_job(db: Session, tenant: Tenant, action: str, payload: dict) -> dict:
    """Trabajo firmado core-api → broker (capa 3 de módulos en el broker). Errores del broker → mismo código al portal."""
    r = _signed_post("/internal/jobs", {"kind": "COMMERCIAL", "action": action, "tenant_id": str(tenant.id),
                                        "modules": modules.effective(tenant), **payload})
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400:
        raise HTTPException(r.status_code, data.get("detail", "El broker de WhatsApp rechazó el envío"))
    return data


def _lead(db: Session, user: User, lead_id: uuid.UUID) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None or lead.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead no encontrado")
    return lead


def _reject_finished(event: Event | None) -> None:
    if event is not None and event.status != EventStatus.CONFIRMED:
        state = "está cancelado" if event.status == EventStatus.CANCELLED else "ya se cerró"
        raise HTTPException(status.HTTP_409_CONFLICT, f"El evento {state}: ya no se manda este mensaje")


class SendRenderIn(BaseModel):
    lead_id: uuid.UUID


@router.post("/renders/{render_id}/send", summary="A05: manda el render como imagen al lead por WhatsApp (cuenta en el consumo)")
def send_render(render_id: uuid.UUID, body: SendRenderIn, user: User = Depends(crm_user), db: Session = Depends(get_db),
                _: User = Depends(whatsapp_module)):
    render = db.get(AIRenderCache, render_id)
    if render is None or render.tenant_id != user.tenant_id or not render.rendered_image_url:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Render no encontrado o todavía no está listo")
    lead = _lead(db, user, body.lead_id)
    url = storage.presign(storage.key_of(render.rendered_image_url), "public", "get", 3600)
    out = send_job(db, db.get(Tenant, user.tenant_id), "SEND_IMAGE",
                   {**dial(db, lead), "url": url, "caption": AI_CAPTION, "lead_id": str(lead.id),
                    "agent_user_id": str(user.id)})
    log(db, lead, user, "WHATSAPP", "Mandó un render de ambientación por WhatsApp")
    db.commit()
    return out


@router.post("/quotations/{quotation_id}/send", summary="A06: manda la cotización en PDF (documento) con el enlace de B04")
def send_quotation_pdf(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db),
                       _: User = Depends(whatsapp_module)):
    q = db.get(Quotation, quotation_id)
    if q is None or q.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    _reject_finished(db.scalar(select(Event).where(Event.quotation_id == q.id)))
    expire_due_quotations(db, q.tenant_id)
    db.refresh(q)
    if q.status not in (QuotationStatus.SENT, QuotationStatus.ACCEPTED):
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero envía la propuesta (congela el desglose) y luego mándala por WhatsApp")
    lead = _editable(_lead(db, user, q.lead_id))
    if q.status == QuotationStatus.SENT:  # ya no se podría aceptar en B04 (#53)
        _reject_past_date(db, q.tenant_id, q.event_date)
    caption = f"Tu propuesta {q.quote_number}. Puedes verla y aceptarla en línea aquí: {proposals.public_url(q.id)}"
    out = send_job(db, db.get(Tenant, user.tenant_id), "SEND_DOCUMENT",
                   {**dial(db, lead), "quotation_id": str(q.id), "filename": f"{q.quote_number}.pdf", "caption": caption,
                    "lead_id": str(lead.id), "agent_user_id": str(user.id)})
    log(db, lead, user, "WHATSAPP", f"Mandó la cotización {q.quote_number} por WhatsApp")
    db.commit()
    return out


def contacts_of(db: Session, lead: Lead) -> list[WaContact]:
    """El primero es el contacto de la conversación: ligado al lead, con su teléfono actual, o el último que escribió."""
    return list(db.scalars(select(WaContact).where(WaContact.tenant_id == lead.tenant_id,
                                                   (WaContact.lead_id == lead.id) | (WaContact.phone.is_not(None) & (WaContact.phone == lead.phone)
                                                                                     & WaContact.lead_id.is_(None)))
                           .order_by(WaContact.lead_id.is_(None), WaContact.phone != lead.phone,
                                     WaContact.last_inbound_at.desc().nulls_last(), WaContact.created_at.desc(), WaContact.id)))
    # por teléfono solo contactos sin lead: igualar el teléfono no abre la conversación de otro lead (security-review 20/11/2026)


def phone_of(db: Session, lead: Lead) -> str | None:
    contacts = contacts_of(db, lead)
    return contacts[0].phone if contacts else lead.phone


def address_of(db: Session, lead: Lead) -> dict:
    """A dónde le escribe el broker: `{phone}` o `{contact_id}` si su conversación llegó sin teléfono. Su identificador solo sirve en el
    número del salón al que escribió: si ese ya no está activo, el teléfono que capturó el vendedor."""
    contacts = contacts_of(db, lead)
    if contacts and contacts[0].phone is None:
        if lead.phone and not db.get(WaChannel, contacts[0].channel_id).enabled:
            return {"phone": lead.phone}
        return {"contact_id": str(contacts[0].id)}
    return {"phone": contacts[0].phone if contacts else lead.phone}


def dial(db: Session, lead: Lead) -> dict:
    """`address_of` para un envío: con el teléfono va desde cuándo se le conoce a este cliente. Si WhatsApp avisó antes que su dueño
    anterior lo dejó, el broker no escribe en la conversación de ese dueño. La fecha es la del teléfono de la ficha: no va si la
    conversación sigue en otro."""
    return _since(db, lead, address_of(db, lead))


def _since(db: Session, lead: Lead, to: dict) -> dict:
    if to.get("phone") and to["phone"] == lead.phone:
        to["phone_since"] = db.scalar(select(phone_captured_at()).where(Lead.id == lead.id)).isoformat()
    return to


@router.get("/leads/{lead_id}/conversation", summary="A03 · Conversación: mensajes del lead por WhatsApp y quién la atiende")
def lead_conversation(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db),
                      _: User = Depends(whatsapp_module)):
    lead = _lead(db, user, lead_id)
    contacts = contacts_of(db, lead)
    if not contacts:
        return {"mode": None, "messages": []}
    rows = db.scalars(select(WaMessage).where(WaMessage.contact_id.in_([c.id for c in contacts]))
                      .order_by(WaMessage.created_at.desc(), WaMessage.id.desc()).limit(300))
    rows = list(rows)[::-1]  # los 300 más recientes, en orden
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_({m.agent_user_id for m in rows if m.agent_user_id}))).all())
    return {"mode": contacts[0].mode, "contact_name": contacts[0].name,
            "messages": [{"id": str(m.id), "direction": m.direction, "sender": m.sender, "agent_name": names.get(m.agent_user_id),
                          "kind": m.kind, "body": m.body, "status": m.status, "created_at": m.created_at.isoformat()} for m in rows]}


class ModeIn(BaseModel):
    mode: str = Field(pattern=r"^(BOT|HUMAN)$")


@router.post("/leads/{lead_id}/conversation/mode", summary="A03: \"Tomar conversación\" (HUMAN) o \"Devolver al bot\" (BOT)")
def set_mode(lead_id: uuid.UUID, body: ModeIn, user: User = Depends(crm_user), db: Session = Depends(get_db),
             _: User = Depends(whatsapp_module)):
    lead = _lead(db, user, lead_id)
    contacts = contacts_of(db, lead)
    if not contacts:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este lead todavía no tiene conversación de WhatsApp")
    for c in contacts:
        c.mode = body.mode
    log(db, lead, user, "CONVERSATION", "Tomó la conversación de WhatsApp" if body.mode == "HUMAN" else "Devolvió la conversación al bot")
    db.commit()
    return {"mode": body.mode}


class AgentMessageIn(BaseModel):
    text: PlainText = Field(min_length=1, max_length=4096)


@router.post("/leads/{lead_id}/conversation/messages", summary="A03: el vendedor escribe (con la conversación tomada; ventana de 24 h)")
def agent_message(lead_id: uuid.UUID, body: AgentMessageIn, user: User = Depends(crm_user), db: Session = Depends(get_db),
                  _: User = Depends(whatsapp_module)):
    lead = _lead(db, user, lead_id)
    taken = next(iter(contacts_of(db, lead)), None)
    if taken is None or taken.mode != "HUMAN":
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero toma la conversación")
    return send_job(db, db.get(Tenant, user.tenant_id), "SEND_TEXT", {**dial(db, lead), "text": body.text, "lead_id": str(lead.id),
                                                                          "agent_user_id": str(user.id)})


@internal.post("/quotation-pdf")
def internal_quotation_pdf(body: dict = Depends(signed_body), db: Session = Depends(get_db)):
    """El broker baja el PDF para subirlo a Meta como documento. Solo con firma interna y del mismo tenant."""
    tenant = _tenant(db, body["tenant_id"])
    q = db.get(Quotation, uuid.UUID(body["quotation_id"]))
    if q is None or q.tenant_id != tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    pdf = quotation_pdf(q.id, _actor(db, tenant.id), db)
    return Response(pdf.body, media_type="application/pdf")


def notify_host(db: Session, lead: Lead, url: str) -> bool:
    """P-43: el enlace de acceso va por WhatsApp (plantilla fuera de la ventana). Si no sale, queda en la bitácora (el pago
    no se pierde) y el ADMIN usa "Reenviar acceso" en la ficha del lead: enlace nuevo, el anterior deja de servir."""
    return _send_access(db, lead, f"¡Tu fecha quedó confirmada! Entra a tu panel de anfitrión para preparar tu evento: {url}", "Reenviar acceso")


def _send_access(db: Session, lead: Lead, text: str, button: str) -> bool:
    """Si Gerencia ya restableció el acceso de este lead, va al teléfono de la ficha que confirmó y no al contacto de la conversación, que
    puede ser la persona equivocada (#140). Sin teléfono en la ficha no se manda: Gerencia copia el enlace."""
    if db.scalar(select(LeadActivity.id).where(LeadActivity.lead_id == lead.id, LeadActivity.kind == HOST_RESET).limit(1)):
        if not lead.phone:
            log(db, lead, None, "HOST", f"No se mandó el acceso del anfitrión: la ficha no tiene teléfono. Un ADMIN puede usar «{button}» y copiar el enlace")
            db.commit()
            return False
        to = _since(db, lead, {"phone": lead.phone})
    else:
        to = dial(db, lead)
    tenant = db.get(Tenant, lead.tenant_id)
    try:
        if Module.WHATSAPP_COMERCIAL not in modules.effective(tenant):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "sin WhatsApp")
        send_job(db, tenant, "SEND_TEXT", {**to, "text": text, "template": "acceso_anfitrion", "lead_id": str(lead.id)})
        return True
    except HTTPException as e:
        log(db, lead, None, "HOST", f"No se pudo mandar el acceso del anfitrión por WhatsApp ({e.status_code}): "
                                    f"un ADMIN puede usar «{button}» en la ficha del lead y copiar el enlace")
        db.commit()
        return False


host_router = APIRouter(prefix="/api/v1/leads", tags=["CRM"])


@host_router.post("/{lead_id}/host-access/resend", summary="P-43: reenviar el acceso del anfitrión (solo ADMIN, lead ganado)")
def resend_host_access(lead_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Enlace nuevo de un solo uso (el anterior deja de servir) por WhatsApp; si no sale, se devuelve para copiarlo."""
    lead = _lead(db, user, lead_id)
    if lead.stage != LeadStage.WON:
        raise HTTPException(status.HTTP_409_CONFLICT, "El acceso del anfitrión existe cuando el lead está ganado")
    event = latest_events(db, [lead]).get(lead.id)
    _reject_finished(event)
    db.refresh(lead, with_for_update={"key_share": True})  # dos clics a la vez no crean dos accesos; otro reenvío sí puede anotar en su bitácora
    host = host_of(db, lead)
    if host is None and event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este lead no tiene acceso de anfitrión")
    own = host is not None and owns_host_account(db, lead, host)
    corrected = host is not None and lead.email and lead.email.lower() != host.email and not (own and host.session_version)
    # sin acceso porque su correo era de otro usuario (DEC #22), o con el correo corregido antes de activar o de una liga por error
    if host is None or corrected:
        url = create_host_access(db, lead)
        db.commit()
        if url is None and account_to_confirm(db, lead):
            raise HTTPException(status.HTTP_409_CONFLICT, "El correo ya es de otro cliente con otro teléfono: confirma en la ficha que es la misma "
                                                          "persona, o corrige el correo y vuelve a reenviar el acceso")
        if url is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "El correo del lead ya pertenece a otro usuario: pide otro correo al cliente, "
                                                          "corrígelo en «Editar datos» y vuelve a reenviar el acceso")
        sent = notify_host(db, lead, url)
        return {"sent": sent, "url": None if sent else url}
    lock_host(db, host)
    if host.session_version:  # ya definió su contraseña: un enlace nuevo le quitaría la cuenta a quien tenga el teléfono del lead
        raise HTTPException(status.HTTP_409_CONFLICT, "El anfitrión ya activó su cuenta; entra con su correo y contraseña. "
                                                      "Si la olvidó, usa «Restablecer acceso»" if own else
                            "Este evento está en la cuenta de otro cliente que ya la activó. Si es la misma persona y olvidó su contraseña, "
                            "captura el mismo teléfono en las dos fichas y usa «Restablecer acceso». Si la otra ficha está archivada, captura "
                            "aquí otro correo y vuelve a reenviar el acceso")
    if not own:  # el token iría al teléfono de este lead y tomaría la cuenta del otro (#49)
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Este evento está ligado a la cuenta de anfitrión de otro lead; reenvía el acceso desde ese lead")
    url = new_invite(db, lead, host.id)
    log(db, lead, user, "HOST", "Generó un enlace nuevo de acceso del anfitrión (el anterior ya no sirve)")
    db.commit()
    sent = notify_host(db, lead, url)
    return {"sent": sent, "url": None if sent else url}


@host_router.get("/{lead_id}/host-access/reset", summary="#140: a quién va el acceso si se restablece (solo ADMIN)")
def preview_reset(lead_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    lead = _won_lead(db, user, lead_id)
    account = resettable_account(db, lead) if lead else None
    if account is None:
        return {"reset": None}
    return {"reset": {"account_id": str(account.id), "account_email": account.email, "email": reset_email(lead, account), "phone": lead.phone,
                      "others": [{"id": str(x.id), "name": " ".join(filter(None, [x.first_name, x.last_name]))}
                                 for x in leads_sharing(db, lead, account)]}}


class ResetIn(BaseModel):
    """Lo que Gerencia vio al confirmar: si mientras tanto cambió, el enlace no se manda a otra persona."""
    account_id: uuid.UUID
    email: PlainText
    phone: PlainText | None


@host_router.post("/{lead_id}/host-access/reset", summary="#140: cierra el acceso del anfitrión y manda uno nuevo al teléfono de la ficha (solo ADMIN)")
def reset_access(lead_id: uuid.UUID, body: ResetIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    lead = _won_lead(db, user, lead_id)
    if lead:
        db.refresh(lead, with_for_update={"key_share": True})
    account = resettable_account(db, lead) if lead else None
    if account is None or (account.id, reset_email(lead, account), lead.phone) != (body.account_id, body.email, body.phone):
        raise HTTPException(status.HTTP_409_CONFLICT, "Los datos cambiaron mientras confirmabas: actualiza la ficha y revisa a quién va el acceso")
    before = account.email
    try:
        url = reset_host_access(db, lead, account)
    except ValueError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "El correo del lead ya pertenece a otro usuario: pide otro correo al cliente, "
                                                      "corrígelo en «Editar datos» y vuelve a restablecer el acceso") from None
    log(db, lead, user, HOST_RESET, f"Restableció el acceso del anfitrión: este evento salió de la cuenta {before}, que es de otro cliente"
        if account.email == before != body.email else
        "Restableció el acceso del anfitrión: la contraseña, las sesiones y los enlaces anteriores ya no sirven")
    db.commit()
    if url is None:
        return {"sent": False, "url": None, "outcome": "CONFIRM"}
    is_link = "/acceso/" in url  # sin él, el correo corregido ya es de otra cuenta de este cliente
    text = f"Tu salón restableció tu acceso. Crea una contraseña nueva para entrar a tu panel de anfitrión: {url}" if is_link \
        else f"Tu evento ya aparece en tu panel de anfitrión: {url} Si aún no creas tu contraseña, usa el enlace que te mandamos antes."
    sent = _send_access(db, lead, text, "Restablecer acceso")
    return {"sent": sent, "url": None if sent else url, "outcome": "LINK" if is_link else "LINKED"}


def _won_lead(db: Session, user: User, lead_id: uuid.UUID) -> Lead | None:
    """El lead ganado con evento vigente: el único que puede ligarse a una cuenta de anfitrión."""
    lead = _lead(db, user, lead_id)
    event = latest_events(db, [lead]).get(lead.id)
    return lead if lead.stage == LeadStage.WON and event and event.status == EventStatus.CONFIRMED else None


@host_router.get("/{lead_id}/host-access", summary="#76: ¿el correo del lead ganado ya es de otro cliente?")
def host_access(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _won_lead(db, user, lead_id)
    account = account_to_confirm(db, lead) if lead else None
    if account is None:
        return {"same_person_as": None}
    other = db.scalar(select(Lead).join(HostInvite, HostInvite.lead_id == Lead.id).where(HostInvite.user_id == account.id)
                      .order_by(HostInvite.created_at).limit(1))
    return {"same_person_as": {"account_id": str(account.id), "name": account.full_name, "phone": mask_phone(other.phone if other else None)}}


class SamePersonIn(BaseModel):
    account_id: uuid.UUID  # la cuenta que el vendedor vio: si mientras tanto cambió, no se liga a otra


@host_router.post("/{lead_id}/host-access/same-person", summary="#76: el vendedor confirma que es la misma persona y se liga a su cuenta")
def confirm_same_person(lead_id: uuid.UUID, body: SamePersonIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _won_lead(db, user, lead_id)
    if lead:
        db.refresh(lead, with_for_update={"key_share": True})
    account = account_to_confirm(db, lead) if lead else None
    if account is None or account.id != body.account_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya no hay nada que confirmar: actualiza la ficha")
    log(db, lead, user, "HOST", "Confirmó que es la misma persona que ya usa ese correo"
        + ("" if account.session_version else "; los enlaces anteriores ya no sirven"))
    url = create_host_access(db, lead, same_person_as=account)
    db.commit()
    if url is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El correo cambió de cuenta mientras confirmabas: actualiza la ficha")
    return {"sent": notify_host(db, lead, url)}  # si no salió, un ADMIN lo manda con «Reenviar acceso»: el enlace no se le da al vendedor
