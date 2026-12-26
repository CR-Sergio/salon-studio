"""Bitácora del lead (A03 · Operativo §2.6). Se escribe en la misma transacción que el cambio."""
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Lead, LeadActivity, User


@dataclass(frozen=True)
class SystemActor:
    """Quien actúa sin ser un usuario (el bot, el cliente en B04). Se pasa donde va un `User`: solo aporta el tenant.
    En la bitácora queda sin `user_id` (A03 lo pinta "Sistema") y con su nombre al inicio (Sprint 10b)."""
    tenant_id: uuid.UUID
    label: str
    id: None = None


HOST_RESET = "HOST_RESET"  # Gerencia restableció el acceso del anfitrión: desde entonces va al teléfono de la ficha (#140)
PHONE_EDITED = "PHONE"  # el vendedor cambió el teléfono: desde entonces ese número es de este cliente


def phone_captured_at():
    """Expresión SQL: desde cuándo se conoce el teléfono vigente de `Lead`."""
    edited = select(func.max(LeadActivity.created_at)).where(LeadActivity.lead_id == Lead.id, LeadActivity.kind == PHONE_EDITED)
    return func.coalesce(edited.correlate(Lead).scalar_subquery(), Lead.created_at)


def log(db: Session, lead: Lead, user: User | SystemActor | None, kind: str, description: str) -> None:
    if isinstance(user, SystemActor):
        description, user = f"{user.label}: {description}", None
    db.add(LeadActivity(lead_id=lead.id, user_id=user.id if user else None, kind=kind, description=description))
