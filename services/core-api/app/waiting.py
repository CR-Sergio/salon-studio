"""Quién espera a una persona del salón (PLAN_FASE3 §3, #115). Se calcula de la conversación guardada: atendida por humano y con un
mensaje del cliente posterior a la última respuesta de alguien del salón."""
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app import modules
from app.models import Lead, Module, Tenant, WaContact, WaMessage


def waiting_leads(db: Session, tenant_id) -> Select | None:
    """Consulta con los ids de esos leads; None si la empresa no tiene WhatsApp (no podría contestar ni quitar el aviso)."""
    if Module.WHATSAPP_COMERCIAL not in modules.effective(db.get(Tenant, tenant_id)):
        return None
    asked = func.max(WaMessage.created_at).filter(WaMessage.direction == "IN")
    answered = func.max(WaMessage.created_at).filter(WaMessage.sender == "AGENT", WaMessage.status != "FAILED")
    return (select(Lead.id)
            .join(WaContact, (WaContact.tenant_id == Lead.tenant_id) & (
                (WaContact.lead_id == Lead.id) | (WaContact.lead_id.is_(None) & (WaContact.phone == Lead.phone))))
            .join(WaMessage, WaMessage.contact_id == WaContact.id)
            .where(Lead.tenant_id == tenant_id, Lead.archived_at.is_(None), WaContact.mode == "HUMAN")
            .group_by(Lead.id)
            .having(asked.is_not(None) & (answered.is_(None) | (asked > answered))))
