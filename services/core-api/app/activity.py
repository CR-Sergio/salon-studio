"""Bitácora del lead (A03 · Operativo §2.6). Se escribe en la misma transacción que el cambio."""
from sqlalchemy.orm import Session

from app.models import Lead, LeadActivity, User


def log(db: Session, lead: Lead, user: User | None, kind: str, description: str) -> None:
    db.add(LeadActivity(lead_id=lead.id, user_id=user.id if user else None, kind=kind, description=description))
