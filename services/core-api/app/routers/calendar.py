"""A04 · Calendario de disponibilidad por recinto (Plan Fase 3 §8, Sprint 9 · Op §1.1 "Calendario de Reservas", §2.1).

Los mismos datos que consultará el bot comercial: eventos confirmados, apartados de 48 h vigentes y citas por recinto.
"Liberar fecha" usa el estado RELEASED que ya existía en DATE_HOLDS ("liberada a mano", DEC).
"""
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, exists, or_, select
from sqlalchemy.orm import Session

from app import clock, payments
from app.db import get_db
from app.models import (Appointment, AppointmentStatus, DateHold, Event, HoldStatus, Lead, LeadActivity, Location, Payment,
                        Quotation, QuotationStatus, User)
from app.routers.business_rules import get_rules
from app.routers.dashboard import _month_range
from app.security import crm_user

router = APIRouter(prefix="/api/v1", tags=["Calendario"])


def _lead_name(lead: Lead) -> str:
    return " ".join(p for p in (lead.first_name, lead.last_name) if p)


def _by_date(entries: list) -> list:
    return sorted(entries, key=lambda e: e["date"])


def _users(db: Session, ids: set) -> dict:
    ids = {i for i in ids if i}
    return {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


@router.get("/calendar", summary="A04: eventos, apartados vigentes y citas por recinto en un mes")
def month_calendar(month: str = Query(pattern=r"^\d{4}-\d{2}$"), user: User = Depends(crm_user), db: Session = Depends(get_db)):
    first, last = _month_range(month)
    tid = user.tenant_id
    tz = clock.tenant_zone(db, tid)
    rules = get_rules(db, tid)
    locations = list(db.scalars(select(Location).where(Location.tenant_id == tid).order_by(Location.name)))
    entries: dict[uuid.UUID | None, list] = {loc.id: [] for loc in locations}  # None: citas sin recinto

    events = db.execute(select(Event, Quotation, Lead).join(Quotation, Quotation.id == Event.quotation_id).join(Lead, Lead.id == Quotation.lead_id)
                        .where(Event.tenant_id == tid, Event.event_date.between(first, last))).all()
    paid = payments.paid_by_quotation(db, Payment.quotation_id.in_([q.id for _, q, _ in events])) if events else {}
    holds = db.execute(select(DateHold, Lead).join(Lead, Lead.id == DateHold.lead_id).where(
        Lead.archived_at.is_(None), DateHold.tenant_id == tid, DateHold.status == HoldStatus.ACTIVE, DateHold.expires_at >= clock.now_utc(),
        DateHold.hold_date.between(first, last))).all()
    start = datetime.combine(first, time.min, tzinfo=tz)
    appts = db.execute(select(Appointment, Lead).join(Lead, Lead.id == Appointment.lead_id).where(
        Lead.archived_at.is_(None), Appointment.tenant_id == tid, Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED]),
        Appointment.scheduled_at >= start, Appointment.scheduled_at < start + timedelta(days=(last - first).days + 1))).all()
    names = _users(db, {lead.assigned_user_id for *_, lead in events} | {lead.assigned_user_id for _, lead in holds})

    for ev, q, lead in events:
        entries.setdefault(ev.location_id, []).append({
            "kind": "EVENT", "id": str(ev.id), "status": ev.status.value, "date": ev.event_date.isoformat(), "title": ev.title,
            "event_type": ev.event_type.value if ev.event_type else None, "guests": ev.max_capacity, "lead_id": str(lead.id),
            "lead_name": _lead_name(lead), "quotation_id": str(q.id), "total": str(q.total), "paid": str(paid.get(q.id, Decimal(0))),
            "executive": names.get(lead.assigned_user_id)})
    today = clock.tenant_today(db, tid)
    # La propuesta del apartado es la que el cliente tiene en la mano: aceptada, enviada vigente y al final el resto
    rank = case((Quotation.status == QuotationStatus.ACCEPTED, 0),
                (and_(Quotation.status == QuotationStatus.SENT, or_(Quotation.valid_until.is_(None), Quotation.valid_until >= today)), 1),
                else_=2)
    for hold, lead in holds:
        q = db.scalar(select(Quotation).where(
            Quotation.lead_id == lead.id, Quotation.location_id == hold.location_id, Quotation.event_date == hold.hold_date,
            ~exists().where(Event.quotation_id == Quotation.id),  # la de un evento cancelado ya no es la de este apartado
        ).order_by(rank, Quotation.created_at.desc()).limit(1))
        percentage = rules.deposit_percentage
        deposit = (q.total * percentage / 100).quantize(Decimal("0.01")) if q else None
        if q and q.status != QuotationStatus.DRAFT and q.breakdown_json:  # el esquema que se congeló al enviarla
            frozen = q.breakdown_json["payments"][0]
            percentage, deposit = frozen["percentage"], frozen["amount"]
        entries.setdefault(hold.location_id, []).append({
            "kind": "HOLD", "id": str(hold.id), "date": hold.hold_date.isoformat(), "expires_at": hold.expires_at.isoformat(),
            "lead_id": str(lead.id), "lead_name": _lead_name(lead), "event_type": lead.event_type.value if lead.event_type else None,
            "guests": q.guest_count if q else None, "quotation_id": str(q.id) if q else None, "total": str(q.total) if q else None,
            "quotation_status": q.status.value if q else None,
            "deposit_required": str(deposit) if deposit is not None else None, "deposit_percentage": str(percentage),
            "executive": names.get(lead.assigned_user_id)})
    for appt, lead in appts:
        local = appt.scheduled_at.astimezone(tz)
        entries.setdefault(appt.location_id, []).append({
            "kind": "APPOINTMENT", "id": str(appt.id), "date": local.date().isoformat(), "time": local.strftime("%H:%M"),
            "title": appt.title, "lead_id": str(lead.id), "lead_name": _lead_name(lead)})

    return {"month": month, "today": today.isoformat(), "hold_hours": rules.tentative_hold_hours, "unassigned": _by_date(entries.pop(None, [])),
            "locations": [{"id": str(loc.id), "name": loc.name, "banquet_capacity": loc.banquet_capacity,
                           "cocktail_capacity": loc.cocktail_capacity, "entries": _by_date(entries[loc.id])}
                          for loc in locations]}


@router.post("/holds/{hold_id}/release", summary="A04: libera a mano un apartado tentativo vigente (DEC DATE_HOLDS · RELEASED)")
def release_hold(hold_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    hold = db.get(DateHold, hold_id, with_for_update=True)
    if hold is None or hold.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apartado no encontrado")
    if hold.status != HoldStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "El apartado ya no está vigente")
    hold.status = HoldStatus.RELEASED
    db.add(LeadActivity(lead_id=hold.lead_id, user_id=user.id, kind="UPDATED",
                        description=f"Fecha liberada desde el calendario: {hold.hold_date.strftime('%d/%m/%Y')}"))
    db.commit()
    return {"ok": True}
