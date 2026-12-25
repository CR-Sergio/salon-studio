"""Bloqueo de fechas · Operativo §2.1 (disponibilidad), §2.3 (apartado y bloqueo con el anticipo).

Notas aprobadas del Sprint 4 (PLAN_FASE1):
- Vencimiento perezoso: antes de apartar o crear un evento, los apartados ACTIVE vencidos de ese recinto y fecha pasan a EXPIRED.
- Validación cruzada: no se aparta una fecha con EVENT, ni se crea un EVENT sobre un apartado ACTIVE de otro lead.
- Un evento por recinto por día (índice único en EVENTS).
"""
import math
import uuid
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from app import clock
from app.activity import SystemActor, log
from app.models import DateHold, Event, EventStatus, HoldStatus, Lead, LeadStage, Quotation, User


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


def lock_lead_holds(db: Session, lead_id: uuid.UUID) -> None:
    """Un apartado por lead (#19): apartar y archivar van en fila. Va después de las cotizaciones y antes del candado de recinto
    y fecha, y no sobre la fila del lead: el pago la actualiza ya con ese candado tomado y se trabarían."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"hold:{lead_id}", 0))))


def release_holds(db: Session, lead: Lead, user: User | SystemActor, reason: str) -> None:
    for hold in db.scalars(select(DateHold).where(DateHold.lead_id == lead.id, DateHold.status == HoldStatus.ACTIVE).with_for_update()):
        hold.status = HoldStatus.RELEASED
        log(db, lead, user, "HOLD", f"Liberó el apartado del {hold.hold_date:%d/%m/%Y} {reason}")


def hours_left(expires_at: datetime) -> int:
    """Horas completas que le quedan a un apartado, redondeadas hacia arriba (Operativo §3.1)."""
    return max(1, math.ceil((expires_at - clock.now_utc()) / timedelta(hours=1)))


def event_on(db: Session, location_id: uuid.UUID, day: date, *where) -> bool:
    """¿Hay un evento que ocupe recinto y fecha? Uno cancelado ya la liberó (P-42)."""
    return db.scalar(select(Event.id).where(Event.location_id == location_id, Event.event_date == day,
                                            Event.status != EventStatus.CANCELLED, *where)) is not None


def ensure_date_free(db: Session, location_id: uuid.UUID, day: date, lead_id: uuid.UUID) -> DateHold | None:
    """Comprueba que el lead puede usar recinto + fecha. Devuelve su propio apartado vigente, si lo tiene.
    Candado transaccional por recinto y fecha (se suelta al commit): apartar y registrar el anticipo se serializan."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"{location_id}:{day.isoformat()}", 0))))
    expire_stale_holds(db, location_id, day)
    if event_on(db, location_id, day):
        raise HTTPException(status.HTTP_409_CONFLICT, "El recinto ya tiene un evento confirmado ese día")
    hold = active_hold(db, location_id, day)
    if hold and hold.lead_id != lead_id:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"La fecha está apartada para otro prospecto hasta el {hold.expires_at.astimezone(clock.tenant_zone(db, hold.tenant_id)).strftime('%d/%m/%Y %H:%M')}")
    return hold


def has_current_event(db: Session, lead: Lead) -> bool:
    """P-42: al cancelar o cerrar, el lead se queda en WON; vigente es solo un evento CONFIRMED.
    Un WON sin ningún evento registrado cuenta como vigente: no hay de dónde saber que terminó."""
    statuses = db.scalars(select(Event.status).join(Quotation, Quotation.id == Event.quotation_id).where(Quotation.lead_id == lead.id)).all()
    return EventStatus.CONFIRMED in statuses or (lead.stage == LeadStage.WON and not statuses)


def taken_by_others(db: Session, quotations: list[Quotation]) -> set[uuid.UUID]:
    """Las cotizaciones cuya fecha y recinto ya son de otro: un apartado vigente o el evento de otro lead.
    Lo leen igual A06, A03 (`date_held_by_other`) y B04, que con esto no aparta y avisa que la fecha ya no está disponible."""
    other = aliased(Quotation)
    held = exists().where(DateHold.location_id == Quotation.location_id, DateHold.hold_date == Quotation.event_date,
                          DateHold.status == HoldStatus.ACTIVE, DateHold.expires_at >= clock.now_utc(), DateHold.lead_id != Quotation.lead_id)
    sold = exists().where(Event.location_id == Quotation.location_id, Event.event_date == Quotation.event_date,
                          Event.status != EventStatus.CANCELLED, Event.quotation_id == other.id, other.lead_id != Quotation.lead_id)
    return set(db.scalars(select(Quotation.id).where(Quotation.id.in_([q.id for q in quotations]), or_(held, sold))))


def taken_by_other(db: Session, q: Quotation) -> bool:
    return q.id in taken_by_others(db, [q])


def confirmed_elsewhere(db: Session, q: Quotation) -> bool:
    """El mismo lead ya tiene el evento de esa fecha y recinto con otra cotización."""
    if not q.location_id or not q.event_date:
        return False
    own = select(Quotation.id).where(Quotation.lead_id == q.lead_id, Quotation.id != q.id)
    return event_on(db, q.location_id, q.event_date, Event.quotation_id.in_(own))
