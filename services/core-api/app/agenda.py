"""Bloqueo de fechas · Operativo §2.1 (disponibilidad), §2.3 (apartado y bloqueo con el anticipo).

Notas aprobadas del Sprint 4 (PLAN_FASE1):
- Vencimiento perezoso: antes de apartar o crear un evento, los apartados ACTIVE vencidos de ese recinto y fecha pasan a EXPIRED.
- Validación cruzada: no se aparta una fecha con EVENT, ni se crea un EVENT sobre un apartado ACTIVE de otro lead.
- Un evento por recinto por día (índice único en EVENTS).
"""
import uuid
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import clock
from app.models import DateHold, Event, HoldStatus


def expire_stale_holds(db: Session, location_id: uuid.UUID, day: date) -> None:
    db.execute(
        update(DateHold)
        .where(DateHold.location_id == location_id, DateHold.hold_date == day, DateHold.status == HoldStatus.ACTIVE,
               DateHold.expires_at < clock.now_utc())
        .values(status=HoldStatus.EXPIRED)
    )


def active_hold(db: Session, location_id: uuid.UUID, day: date) -> DateHold | None:
    return db.scalar(select(DateHold).where(DateHold.location_id == location_id, DateHold.hold_date == day,
                                            DateHold.status == HoldStatus.ACTIVE, DateHold.expires_at >= clock.now_utc()))


def ensure_date_free(db: Session, location_id: uuid.UUID, day: date, lead_id: uuid.UUID) -> DateHold | None:
    """Comprueba que el lead puede usar recinto + fecha. Devuelve su propio apartado vigente, si lo tiene."""
    expire_stale_holds(db, location_id, day)
    if db.scalar(select(Event.id).where(Event.location_id == location_id, Event.event_date == day)):
        raise HTTPException(status.HTTP_409_CONFLICT, "El recinto ya tiene un evento confirmado ese día")
    hold = active_hold(db, location_id, day)
    if hold and hold.lead_id != lead_id:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"La fecha está apartada para otro prospecto hasta el {hold.expires_at.astimezone(clock.tenant_zone(db, hold.tenant_id)).strftime('%d/%m/%Y %H:%M')}")
    return hold
