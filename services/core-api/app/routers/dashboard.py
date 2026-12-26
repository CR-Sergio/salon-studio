"""Dashboard A01 · definiciones en DEC "Diseño del Sprint 4" · Operativo §2.3, §3.1."""
import calendar
import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock, payments
from app.db import get_db
from app.models import Event, EventStatus, EventType, Lead, LeadStage, Location, Payment, PaymentKind, Quotation, User
from app.security import crm_user
from app.waiting import waiting_leads

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])
NOT_CANCELLED = Event.status != EventStatus.CANCELLED  # Q12: un evento cancelado no cuenta
LABEL = {"SECOND": "2.º pago", "FINAL": "Liquidación"}


class UpcomingEvent(BaseModel):
    id: uuid.UUID
    title: str
    event_type: EventType | None
    event_date: date
    location: str
    guests: int | None
    quotation_id: uuid.UUID
    quote_number: str
    payment_status: str  # "Anticipo recibido" | "2.º pago recibido" | "Liquidado"


class PaymentAlert(BaseModel):
    event_title: str
    quotation_id: uuid.UUID
    quote_number: str
    installment: str
    amount_due: Decimal
    due_date: date
    overdue: bool
    days: int  # días de atraso (overdue) o que faltan


class EventToClose(BaseModel):  # Q30: ya pasó su día y nadie lo cerró (sin cierre automático)
    id: uuid.UUID
    title: str
    event_date: date


class WaitingLead(BaseModel):  # #115: pidió una persona (o ya la atiende una) y nadie le ha contestado
    lead_id: uuid.UUID
    name: str


class DashboardOut(BaseModel):
    month: str
    leads_active: int
    leads_new_7d: int
    won: int
    lost: int
    conversion_rate: Decimal | None  # WON / (WON + LOST), en %
    events_month: int
    events_month_by_type: dict[str, int]
    deposits_month: Decimal
    deposits_prev_month: Decimal
    upcoming_events: list[UpcomingEvent]  # los 8 más cercanos
    upcoming_total: int
    payment_alerts: list[PaymentAlert]
    events_to_close: list[EventToClose]
    waiting_advisor: list[WaitingLead]


def _month_range(month: str) -> tuple[date, date]:
    try:
        year, mon = (int(x) for x in month.split("-"))
        return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Usa el mes como AAAA-MM")


def _pending(q: Quotation, paid: Decimal):
    """Parcialidades sin cubrir, en orden, según el esquema congelado al enviar (Operativo §3.1).
    Lo que falte del anticipo se suma a la primera."""
    cumulative, billed = Decimal(0), paid
    for p in q.breakdown_json["payments"]:
        cumulative += Decimal(p["amount"])
        if p["kind"] != "DEPOSIT" and billed < cumulative:
            due = date.fromisoformat(p["due_date"]) if p["due_date"] else None
            yield p["kind"], cumulative - billed, due
            billed = cumulative


@router.get("/summary", response_model=DashboardOut, summary="Resumen del dashboard (A01); location_id = el recinto activo de la barra")
def summary(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"), location_id: uuid.UUID | None = None,
            user: User = Depends(crm_user), db: Session = Depends(get_db)):
    if location_id and db.scalar(select(Location.id).where(Location.id == location_id, Location.tenant_id == user.tenant_id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recinto no encontrado")
    today = clock.tenant_today(db, user.tenant_id)
    month = month or today.strftime("%Y-%m")
    start, end = _month_range(month)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    t = user.tenant_id

    # Recinto activo (como el Kanban): leads por su recinto preferido; eventos y pagos por el recinto del evento o de la cotización
    at = lambda col: [col == location_id] if location_id else []  # noqa: E731
    leads = select(func.count()).select_from(Lead).where(Lead.tenant_id == t, Lead.archived_at.is_(None), *at(Lead.preferred_location_id))
    count_stage = lambda st: db.scalar(leads.where(Lead.stage == st))  # noqa: E731
    won, lost = count_stage(LeadStage.WON), count_stage(LeadStage.LOST)

    events_month = db.execute(
        select(Event.event_type, func.count()).where(Event.tenant_id == t, NOT_CANCELLED, Event.event_date.between(start, end), *at(Event.location_id))
        .group_by(Event.event_type)
    ).all()

    deposits = lambda a, b: db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).join(  # noqa: E731
        Quotation, Quotation.id == Payment.quotation_id).where(
        Payment.tenant_id == t, Payment.kind == PaymentKind.DEPOSIT, Payment.paid_at.between(a, b), *at(Quotation.location_id)))

    paid_sums = select(Payment.quotation_id, func.sum(Payment.amount).label("paid")).where(
        payments.RECEIVED, Payment.tenant_id == t).group_by(Payment.quotation_id).subquery()
    paid_col = func.coalesce(paid_sums.c.paid, 0)
    events = (select(Event, Quotation, Location.name, paid_col).join(Quotation, Quotation.id == Event.quotation_id)
              .join(Location, Location.id == Event.location_id).outerjoin(paid_sums, paid_sums.c.quotation_id == Quotation.id)
              .where(Event.tenant_id == t, NOT_CANCELLED, *at(Event.location_id)).order_by(Event.event_date))
    is_upcoming = (Event.status == EventStatus.CONFIRMED, Event.event_date >= today)

    upcoming = []
    for event, q, location, paid in db.execute(events.where(*is_upcoming).limit(8)):
        kind = next((k for k, _, _ in _pending(q, paid)), None)
        label = "Liquidado" if paid >= q.total else ("2.º pago recibido" if kind == "FINAL" else "Anticipo recibido")
        upcoming.append(UpcomingEvent(id=event.id, title=event.title, event_type=event.event_type, event_date=event.event_date,
                                      location=location, guests=event.max_capacity, quotation_id=q.id, quote_number=q.quote_number,
                                      payment_status=label))

    alerts = []  # sin límite de antigüedad: una deuda sigue hasta que se pague
    for event, q, _, paid in db.execute(events.where(paid_col < Quotation.total)):
        for kind, amount, due_date in _pending(q, paid):
            if due_date and due_date <= today + timedelta(days=7):
                alerts.append(PaymentAlert(event_title=event.title, quotation_id=q.id, quote_number=q.quote_number, installment=LABEL[kind],
                                           amount_due=amount, due_date=due_date, overdue=due_date < today, days=abs((due_date - today).days)))

    waiting = waiting_leads(db, t)
    # sin recinto preferido (lo normal al llegar por WhatsApp) se avisa en cualquier recinto: nadie más lo vería
    here = [(Lead.preferred_location_id == location_id) | Lead.preferred_location_id.is_(None)] if location_id else []
    waiting = [] if waiting is None else db.scalars(select(Lead).where(Lead.id.in_(waiting), *here).order_by(Lead.updated_at)).all()

    return DashboardOut(
        month=month,
        waiting_advisor=[WaitingLead(lead_id=x.id, name=" ".join(filter(None, [x.first_name, x.last_name]))) for x in waiting],
        leads_active=db.scalar(leads.where(Lead.stage.notin_([LeadStage.WON, LeadStage.LOST]))),
        leads_new_7d=db.scalar(leads.where(Lead.created_at >= clock.now_utc() - timedelta(days=7))),
        won=won,
        lost=lost,
        conversion_rate=(Decimal(won * 100) / (won + lost)).quantize(Decimal("0.1")) if won + lost else None,
        events_month=sum(n for _, n in events_month),
        events_month_by_type={(et.value if et else "SIN_TIPO"): n for et, n in events_month},
        deposits_month=deposits(start, end),
        deposits_prev_month=deposits(prev_start, prev_end),
        upcoming_events=upcoming,
        upcoming_total=db.scalar(select(func.count()).select_from(Event).where(Event.tenant_id == t, *is_upcoming, *at(Event.location_id))),
        payment_alerts=sorted(alerts, key=lambda a: a.due_date),
        events_to_close=[EventToClose(id=e.id, title=e.title, event_date=e.event_date) for e in db.scalars(
            select(Event).where(Event.tenant_id == t, Event.status == EventStatus.CONFIRMED, Event.event_date < today, *at(Event.location_id))
            .order_by(Event.event_date))],
    )
