"""Sprint 10 (PLAN_FASE3 §3, §6 y §10): envíos que pide el portal y conversación del lead.

- A05 "Enviar por WhatsApp": el render como imagen, con la leyenda "Representación ilustrativa generada con IA".
- A06 "Enviar por WhatsApp": la cotización en PDF como documento, con el enlace firmado de B04.
- A03 pestaña "Conversación": mensajes, "Tomar conversación" / "Devolver al bot" y el vendedor escribiendo.
Cada envío es un trabajo firmado al broker, que cuenta en el consumo y respeta la ventana de 24 h.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import modules, proposals, storage
from app.activity import log
from app.db import get_db
from app.models import AIRenderCache, Lead, Module, Quotation, QuotationStatus, Tenant, User, WaContact, WaMessage
from app.routers.bot_tools import _actor
from app.routers.quotations import quotation_pdf
from app.routers.whatsapp import _signed_post, _tenant, signed_body
from app.security import crm_user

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
                   {"phone": lead.phone, "url": url, "caption": AI_CAPTION, "lead_id": str(lead.id)})
    log(db, lead, user, "WHATSAPP", "Mandó un render de ambientación por WhatsApp")
    db.commit()
    return out


@router.post("/quotations/{quotation_id}/send", summary="A06: manda la cotización en PDF (documento) con el enlace de B04")
def send_quotation_pdf(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db),
                       _: User = Depends(whatsapp_module)):
    q = db.get(Quotation, quotation_id)
    if q is None or q.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    if q.status not in (QuotationStatus.SENT, QuotationStatus.ACCEPTED):
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero envía la propuesta (congela el desglose) y luego mándala por WhatsApp")
    lead = _lead(db, user, q.lead_id)
    caption = f"Tu propuesta {q.quote_number}. Puedes verla y aceptarla en línea aquí: {proposals.public_url(q.id)}"
    out = send_job(db, db.get(Tenant, user.tenant_id), "SEND_DOCUMENT",
                   {"phone": lead.phone, "quotation_id": str(q.id), "filename": f"{q.quote_number}.pdf", "caption": caption,
                    "lead_id": str(lead.id)})
    log(db, lead, user, "WHATSAPP", f"Mandó la cotización {q.quote_number} por WhatsApp")
    db.commit()
    return out


def contacts_of(db: Session, lead: Lead) -> list[WaContact]:
    return list(db.scalars(select(WaContact).where(WaContact.tenant_id == lead.tenant_id,
                                                   (WaContact.lead_id == lead.id) | (WaContact.phone == lead.phone))))


@router.get("/leads/{lead_id}/conversation", summary="A03 · Conversación: mensajes del lead por WhatsApp y quién la atiende")
def lead_conversation(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _lead(db, user, lead_id)
    contacts = contacts_of(db, lead)
    if not contacts:
        return {"mode": None, "messages": []}
    rows = db.scalars(select(WaMessage).where(WaMessage.contact_id.in_([c.id for c in contacts]))
                      .order_by(WaMessage.created_at, WaMessage.id).limit(300))
    return {"mode": contacts[0].mode, "messages": [{"id": str(m.id), "direction": m.direction, "kind": m.kind, "body": m.body,
                                                    "status": m.status, "created_at": m.created_at.isoformat()} for m in rows]}


class ModeIn(BaseModel):
    mode: str = Field(pattern=r"^(BOT|HUMAN)$")


@router.post("/leads/{lead_id}/conversation/mode", summary="A03: \"Tomar conversación\" (HUMAN) o \"Devolver al bot\" (BOT)")
def set_mode(lead_id: uuid.UUID, body: ModeIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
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
    text: str = Field(min_length=1, max_length=4096)


@router.post("/leads/{lead_id}/conversation/messages", summary="A03: el vendedor escribe (con la conversación tomada; ventana de 24 h)")
def agent_message(lead_id: uuid.UUID, body: AgentMessageIn, user: User = Depends(crm_user), db: Session = Depends(get_db),
                  _: User = Depends(whatsapp_module)):
    lead = _lead(db, user, lead_id)
    contacts = contacts_of(db, lead)
    if not contacts or contacts[0].mode != "HUMAN":
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero toma la conversación")
    return send_job(db, db.get(Tenant, user.tenant_id), "SEND_TEXT", {"phone": lead.phone, "text": body.text, "lead_id": str(lead.id)})


@internal.post("/quotation-pdf")
async def internal_quotation_pdf(request: Request, db: Session = Depends(get_db)):
    """El broker baja el PDF para subirlo a Meta como documento. Solo con firma interna y del mismo tenant."""
    body = await signed_body(request)
    tenant = _tenant(db, body["tenant_id"])
    q = db.get(Quotation, uuid.UUID(body["quotation_id"]))
    if q is None or q.tenant_id != tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    pdf = quotation_pdf(q.id, _actor(db, tenant.id), db)
    return Response(pdf.body, media_type="application/pdf")


def notify_host(db: Session, lead: Lead, url: str) -> None:
    """P-43: el enlace de acceso va por WhatsApp (plantilla fuera de la ventana). Si no sale, queda en la bitácora para
    del ejecutivo (el pago no se pierde). shortcut: el enlace no se guarda en claro, así que reenviarlo exige una invitación
    nueva; pendiente "Reenviar acceso del anfitrión" en DECISIONES."""
    tenant = db.get(Tenant, lead.tenant_id)
    text = f"¡Tu fecha quedó confirmada! Entra a tu panel de anfitrión para preparar tu evento: {url}"
    try:
        send_job(db, tenant, "SEND_TEXT", {"phone": lead.phone, "text": text, "template": "acceso_anfitrion", "lead_id": str(lead.id)})
    except HTTPException as e:
        log(db, lead, None, "HOST", f"No se pudo mandar el acceso del anfitrión por WhatsApp ({e.status_code}); hay que reenviárselo")
        db.commit()
