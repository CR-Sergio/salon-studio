"""Sprint 11b · A10 y cancelación desde el portal (SPRINT11B_DISENO §5.1-§5.3 · Operativo §2.6, §3.1 · P-42, Q13, Q14, Q28-Q40).

Cerrar y cancelar son idempotentes: repetirlos devuelve lo guardado con `replayed: true`, sin avisar ni calcular. Cancelar es
final; un cierre lo reabre solo ADMIN (MrM 24/12/2026).
Orden de candados: cotización y luego evento, el mismo que `register_payment`.
"""
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity, arrivals, clock, event_lifecycle as lifecycle, modules, outgoing, payments
from app.db import get_db
from app.models import (CancelNotice, DecorationCatalog, Event, EventDetails, EventStatus, Guest, Invitation, Lead, Location, Module, Quotation, SurveyResponse,
                        Tenant, User)
from app.pricing import money
from app.routers import whatsapp
from app.routers.business_rules import get_rules
from app.routers.events import _event, _event_out
from app.routers.guest_tools import event_phrase
from app.routers.survey_tools import expected_recipients, survey_phase
from app.routers.whatsapp import _signed_post
from app.routers.whatsapp_portal import dial
from app.schemas import NO_NUL
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/events", tags=["Cierre y cancelación"])


class ExtraLineIn(BaseModel):  # Operativo §2.6 "horas extra o consumos adicionales" · Q32
    catalog_item_id: uuid.UUID
    quantity: Decimal = Field(ge=Decimal("0.01"), max_digits=10, decimal_places=2)


class ClosureIn(BaseModel):
    attendance: int = Field(ge=0, le=100_000)  # Q14: la llena el escáner y el salón la puede corregir
    extras: list[ExtraLineIn] = Field(default=[], max_length=50)


class CloseIn(ClosureIn):
    entered_persons: int | None = Field(default=None, ge=0)  # las entradas que mostraba A10 al confirmar
    total: Decimal | None = None  # el total de extras que mostraba A10 al confirmar


class CancelShown(BaseModel):
    paid_total: Decimal
    refund_amount: Decimal


class CancelIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=NO_NUL)]
    notify_guests: bool = False
    shown: CancelShown | None = None  # los montos que mostraba el diálogo al confirmar


def _conflict(code: str, message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, {"code": code, "message": message})


def _locked(db: Session, user: User, event_id: uuid.UUID) -> tuple[Quotation, Event]:
    event = _event(db, user, event_id)
    q = db.scalar(select(Quotation).where(Quotation.id == event.quotation_id).with_for_update().execution_options(populate_existing=True))
    return q, db.scalar(select(Event).where(Event.id == event.id).with_for_update().execution_options(populate_existing=True))


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    return db.scalar(select(User.full_name).where(User.id == user_id)) if user_id else None


# ---------- cancelar (P-42) ----------
def _quote_cancellation(db: Session, event: Event) -> lifecycle.CancellationQuote:
    """Q12: solo antes de la fecha del evento, contada en la zona del salón."""
    if event.status == EventStatus.CLOSED:
        raise _conflict("EVENT_CLOSED", "El evento ya se cerró: no se puede cancelar")
    quote = lifecycle.cancellation_quote(get_rules(db, event.tenant_id).cancellation_policy_json, event.event_date,
                                         clock.tenant_today(db, event.tenant_id), payments.paid_total(payments.of_quotation(db, event.quotation_id)))
    if quote.days_before < 1:
        raise _conflict("EVENT_DATE_PASSED", "Un evento solo se cancela antes de su fecha")
    return quote


def _invited(event_id: uuid.UUID):
    """Q13: los invitados a los que sí les salió la invitación."""
    return select(Guest.id).join(Invitation, Invitation.guest_id == Guest.id).where(
        Guest.event_id == event_id, Guest.has_whatsapp, Invitation.sent_at.is_not(None))


def _guests_enabled(db: Session, event: Event) -> bool:
    return Module.WHATSAPP_INVITADOS.value in modules.effective(db.get(Tenant, event.tenant_id))


def _guest_notices(db: Session, event: Event) -> dict | None:
    if not event.notify_guests:
        return None
    rows = list(db.scalars(select(CancelNotice).where(CancelNotice.event_id == event.id)))
    return {"enabled": _guests_enabled(db, event), "recipients": len(rows), **outgoing.counts(rows)}


def _cancellation_out(db: Session, event: Event) -> dict:
    return {"days_before": event.cancel_days_before, "refund_percentage": str(event.refund_percentage), "paid_total": str(event.paid_total_at_cancel),
            "refund_amount": str(event.refund_amount), "reason": event.cancel_reason, "notify_guests": event.notify_guests,
            "guest_notices": _guest_notices(db, event),
            "cancelled_at": event.cancelled_at.isoformat(), "cancelled_by": _name(db, event.cancelled_by)}


@router.get("/{event_id}/cancellation", summary="A10: días de anticipación, porcentaje y monto del reembolso antes de cancelar (P-42)")
def get_cancellation(event_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    if event.status == EventStatus.CANCELLED:
        return _cancellation_out(db, event)
    quote = _quote_cancellation(db, event)
    invited = db.scalar(select(func.count()).select_from(_invited(event.id).subquery()))
    return {"days_before": quote.days_before, "refund_percentage": str(quote.refund_percentage), "paid_total": str(quote.paid_total),
            "refund_amount": str(quote.refund_amount), "invited_guests": invited}


@router.post("/{event_id}/cancel", summary="Cancela el evento (solo ADMIN): congela el reembolso, libera la fecha y avisa (P-42)")
def cancel_event(event_id: uuid.UUID, body: CancelIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    get_rules(db, user.tenant_id)  # si faltan las crea con commit: tiene que pasar antes de los candados o los suelta
    q, event = _locked(db, user, event_id)
    if event.status == EventStatus.CANCELLED:
        return {**_cancellation_out(db, event), "replayed": True, "host_notice": None}
    quote = _quote_cancellation(db, event)
    if body.shown and (body.shown.paid_total, body.shown.refund_amount) != (quote.paid_total, quote.refund_amount):
        raise _conflict("REFUND_CHANGED", f"El reembolso cambió mientras confirmabas: ahora son ${quote.refund_amount:,.2f} MXN de "
                                          f"${quote.paid_total:,.2f} pagados. No se canceló nada: revisa los montos y vuelve a confirmar")
    event.status, event.cancelled_at, event.cancelled_by = EventStatus.CANCELLED, clock.now_utc(), user.id
    event.cancel_reason, event.notify_guests, event.cancel_days_before = body.reason, body.notify_guests, quote.days_before
    event.refund_percentage, event.paid_total_at_cancel, event.refund_amount = quote.refund_percentage, quote.paid_total, quote.refund_amount
    if body.notify_guests:
        db.add_all(CancelNotice(tenant_id=event.tenant_id, event_id=event.id, guest_id=g) for g in db.scalars(_invited(event.id)))
    lead = db.get(Lead, q.lead_id)
    activity.log(db, lead, user, "EVENT", f"Canceló el evento del {event.event_date:%d/%m/%Y} ({quote.days_before} días antes): reembolso de "
                                          f"${quote.refund_amount:,.2f} MXN ({_percent(quote.refund_percentage)} % de lo pagado). Motivo: {body.reason}")
    db.commit()  # antes del broker: authorize-send revisa que el evento ya esté CANCELLED
    host_notice = _send_cancel_notice(db, event, lead)
    if host_notice:
        activity.log(db, lead, None, "EVENT", f"El aviso de cancelación no le llegó al anfitrión por WhatsApp ({host_notice}): avísale por otro medio")
        db.commit()
    return {**_cancellation_out(db, event), "replayed": False, "host_notice": host_notice}


def _percent(value: Decimal) -> str:
    return f"{float(value):g}"


def _send_cancel_notice(db: Session, event: Event, lead: Lead) -> str | None:
    """El aviso al anfitrión, con monto y porcentaje, por el módulo comercial; el mismo trabajo despierta al broker para que
    mande ya los de los invitados (cancel_notices), que si no salen esperan al tick. Regresa por qué no le llegó al anfitrión, o None. La cancelación queda guardada en cualquier caso."""
    tenant = db.get(Tenant, event.tenant_id)
    active = modules.effective(tenant)
    kind = next((k for k, m in whatsapp.MODULE_BY_KIND.items() if m.value in active), None)
    if kind is None:
        return modules.why_off(tenant, Module.WHATSAPP_COMERCIAL)["code"]
    location = db.get(Location, event.location_id)
    hosts = db.scalar(select(EventDetails.host_names).where(EventDetails.event_id == event.id))
    host_detail = (f"Tu reembolso es de ${event.refund_amount:,.2f} MXN, el {_percent(event.refund_percentage)} % de lo pagado."
                   if event.refund_amount else "Según la política de cancelación, no corresponde reembolso.")
    try:
        r = _signed_post("/internal/jobs", {
            "kind": kind, "action": "SEND_CANCEL_NOTICE", "tenant_id": str(event.tenant_id), "event_id": str(event.id), "modules": active,
            "host": {**dial(db, lead), "lead_id": str(lead.id), "vars": {
                "name": lead.first_name, "event": event_phrase(db, event, hosts), "event_date": event.event_date.isoformat(), "location": location.name,
                "detail": host_detail}}})
    except HTTPException:
        return "BROKER_UNAVAILABLE"
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400:
        detail = data.get("detail")
        return detail.get("code", "NOT_SENT") if isinstance(detail, dict) else "NOT_SENT"
    return data.get("host_error")


# ---------- cerrar (Operativo §2.6) ----------
def _extras(db: Session, user: User, event: Event, extras: list[ExtraLineIn]) -> list[lifecycle.ClosureLine]:
    """Q32: insumos del catálogo del salón, con copia de nombre, unidad y precio del día del cierre. Al volver a cerrar, lo que ya
    estaba cobrado conserva el precio de entonces aunque el catálogo haya cambiado."""
    lines = {str(i.id): (i.item_name, i.charge_unit.value, i.unit_price) for i in db.scalars(select(DecorationCatalog).where(
        DecorationCatalog.id.in_([e.catalog_item_id for e in extras]), DecorationCatalog.tenant_id == user.tenant_id,
        DecorationCatalog.archived_at.is_(None), DecorationCatalog.offered()))}
    lines |= {x["catalog_item_id"]: (x["name"], x["charge_unit"], Decimal(x["unit_price"]))
              for x in (event.closure_json or {}).get("lines", []) if x["catalog_item_id"]}
    if any(str(e.catalog_item_id) not in lines for e in extras):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Un concepto extra no está en el catálogo activo del salón o no tiene precio")
    return [lifecycle.ClosureLine(str(e.catalog_item_id), name, unit, e.quantity, price) for e in extras for name, unit, price in [lines[str(e.catalog_item_id)]]]


def _confirmed_persons(db: Session, event: Event) -> int:
    return db.scalar(select(func.coalesce(func.sum(Guest.party_size), 0)).where(Guest.event_id == event.id, arrivals.attending()))


def _calculate(db: Session, user: User, event: Event, body: ClosureIn) -> lifecycle.Closure:
    q = db.get(Quotation, event.quotation_id)
    return lifecycle.closure(lifecycle.terms(q.breakdown_json, event.max_capacity), body.attendance, _extras(db, user, event, body.extras),
                             _confirmed_persons(db, event))


def _closed_out(db: Session, event: Event) -> dict:
    closed = event.status == EventStatus.CLOSED
    return {"closure": event.closure_json if closed else None, "previous_closure": None if closed else event.closure_json, "closed_at": event.closed_at.isoformat() if event.closed_at else None, "closed_by": _name(db, event.closed_by),
            "survey_due_at": event.survey_due_at.isoformat() if event.survey_due_at else None}


@router.get("/{event_id}/closure", summary="A10: aforo contratado, tolerancia, saldo, personas confirmadas y el cierre guardado")
def get_closure(event_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    q = db.get(Quotation, event.quotation_id)
    registered = payments.of_quotation(db, q.id)
    paid = payments.paid_total(registered)
    t = lifecycle.terms(q.breakdown_json, event.max_capacity)
    today = clock.tenant_today(db, event.tenant_id)
    confirmed = event.status == EventStatus.CONFIRMED
    return {"event": _event_out(db, event), "quotation_id": str(q.id), "quote_number": q.quote_number,
            "contracted": t.contracted, "tolerance_guests": t.tolerance_guests, "threshold": t.threshold,
            "extra_guest_price": str(t.extra_guest_price), "tax_percentage": str(t.tax_percentage), "confirmed_persons": _confirmed_persons(db, event),
            "entered_persons": arrivals.people_entered(db, event.id), "door_used": arrivals.door_used(db, event.id),
            "total": str(q.total), "paid_total": str(paid), "balance": str(money(q.total - paid)), "refunded_total": str(payments.refunded_total(registered)),
            "sends_survey": not lifecycle.survey_too_late(event.closed_at or clock.now_utc(), event.event_date, clock.tenant_zone(db, event.tenant_id)),
            "can_close": confirmed and today >= event.event_date, "can_cancel": confirmed and today < event.event_date,
            "cancellation": _cancellation_out(db, event) if event.status == EventStatus.CANCELLED else None, **_closed_out(db, event)}


@router.post("/{event_id}/closure/preview", summary="A10: el cierre calculado con lo capturado, sin guardarlo")
def preview_closure(event_id: uuid.UUID, body: ClosureIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _calculate(db, user, _event(db, user, event_id), body).as_json()


@router.post("/{event_id}/close", summary="Cierra el evento con la asistencia a mano y los consumos extra; programa la encuesta (Operativo §2.6)")
def close_event(event_id: uuid.UUID, body: CloseIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q, event = _locked(db, user, event_id)
    if event.status == EventStatus.CLOSED:
        return {**_closed_out(db, event), "replayed": True}
    if event.status == EventStatus.CANCELLED:
        raise _conflict("EVENT_CANCELLED", "El evento está cancelado: no se puede cerrar")
    if clock.tenant_today(db, event.tenant_id) < event.event_date:  # Q30
        raise _conflict("EVENT_NOT_HELD_YET", "El evento se cierra desde el día en que se celebra")
    entered = arrivals.people_entered(db, event.id)
    if body.entered_persons is not None and body.entered_persons != entered:  # el excedente sale de aquí
        raise _conflict("ARRIVALS_CHANGED", f"Mientras cerrabas cambiaron las entradas: la puerta registra {entered}. Revisa los asistentes y vuelve a cerrar")
    result = _calculate(db, user, event, body)
    if body.total is not None and body.total != result.total:
        raise _conflict("TOTAL_CHANGED", f"El total de consumos extraordinarios cambió mientras confirmabas: ahora es ${result.total:,.2f} MXN. "
                                         "El evento no se cerró: revisa los cargos y vuelve a cerrar")
    now = clock.now_utc()
    survey_due_at = lifecycle.survey_due_at(now, event.event_date, clock.tenant_zone(db, event.tenant_id))
    event.status, event.closed_at, event.closed_by = EventStatus.CLOSED, now, user.id
    event.closure_json, event.survey_due_at = result.as_json(), survey_due_at
    activity.log(db, db.get(Lead, q.lead_id), user, "EVENT", f"Evento cerrado: {result.attendance} asistentes, consumos extra por ${result.total:,.2f} MXN")
    db.commit()
    return {**_closed_out(db, event), "replayed": False}


@router.post("/{event_id}/reopen", summary="A10: reabre un evento cerrado (solo ADMIN) para corregir asistentes y consumos (MrM 24/12/2026)")
def reopen_event(event_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    """`closure_json` se queda como borrador del siguiente cierre. La encuesta que no ha salido espera a que se vuelva a cerrar."""
    q, event = _locked(db, user, event_id)
    if event.status == EventStatus.CONFIRMED and event.closure_json:
        return {**_closed_out(db, event), "replayed": True}
    if event.status != EventStatus.CLOSED:
        raise _conflict("EVENT_NOT_CLOSED", "El evento no está cerrado")
    if clock.tenant_today(db, event.tenant_id) >= event.event_date + timedelta(days=lifecycle.RETENTION_DAYS):  # P-45 no toca un evento abierto
        raise _conflict("REOPEN_TOO_LATE", "Ya pasaron 90 días del evento y toca borrar los datos de sus invitados: el cierre ya no se puede reabrir")
    event.status, event.closed_at, event.closed_by, event.survey_due_at = EventStatus.CONFIRMED, None, None, None
    before = event.closure_json
    activity.log(db, db.get(Lead, q.lead_id), user, "EVENT",
                 f"Reabrió el evento. El cierre decía {before['attendance']} asistentes y consumos extra por ${Decimal(before['total']):,.2f} MXN")
    db.commit()
    return {**_closed_out(db, event), "replayed": False}


# ---------- encuesta (C05) ----------
def _average(values: list[int]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


@router.get("/{event_id}/survey", summary="A10: hora programada, destinatarios, respuestas y promedios de la encuesta (P-46)")
def get_survey(event_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    event = _event(db, user, event_id)
    rows = db.execute(select(SurveyResponse, Guest.first_name).outerjoin(Guest, Guest.id == SurveyResponse.guest_id)
                      .where(SurveyResponse.event_id == event.id).order_by(SurveyResponse.guest_id.is_not(None), Guest.first_name)).all()
    surveys = [s for s, _ in rows]
    answered = [s for s in surveys if s.salon or s.banquet or s.service or s.comment_at]  # P-45 borra el texto, no que contestó
    return {
        "enabled": _guests_enabled(db, event), "phase": survey_phase(event, clock.now_utc(), clock.tenant_zone(db, event.tenant_id)),
        "due_at": event.survey_due_at.isoformat() if event.survey_due_at else None,
        "recipients": len(rows) or expected_recipients(db, event), "answered": len(answered), **outgoing.counts(surveys),
        "averages": {q: _average([v for s in surveys if (v := getattr(s, q))]) for q in ("salon", "banquet", "service")},
        "responses": [{"recipient": name or "Anfitrión", "is_host": s.guest_id is None, "salon": s.salon, "banquet": s.banquet, "service": s.service,
                       "comment": s.comment} for s, name in rows if s in answered],
    }
