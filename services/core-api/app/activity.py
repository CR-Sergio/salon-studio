"""Bitácora del lead (A03 · Operativo §2.6). Se escribe en la misma transacción que el cambio."""
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Lead, LeadActivity, User


@dataclass(frozen=True)
class SystemActor:
    """Quien actúa sin ser un usuario (el bot, el cliente en B04). Se pasa donde va un `User`: solo aporta el tenant.
    En la bitácora queda sin `user_id` (A03 lo pinta "Sistema") y con su nombre al inicio (Sprint 10b)."""
    tenant_id: uuid.UUID
    label: str
    id: None = None


def log(db: Session, lead: Lead, user: User | SystemActor | None, kind: str, description: str) -> None:
    if isinstance(user, SystemActor):
        description, user = f"{user.label}: {description}", None
    db.add(LeadActivity(lead_id=lead.id, user_id=user.id if user else None, kind=kind, description=description))
