"""Sprint 11b · rutas internas firmadas para el tick del broker: encuesta C05 (P-46, Q13, Q37), avisos de cancelación a
invitados (P-42) y borrado P-45 (Q16, Q34-Q36).

El core-api decide a quién le toca y guarda; el broker manda la plantilla y borra las conversaciones, que son suyas.
"""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import Date, cast, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, aliased

from app import clock, modules, outgoing, survey_flow
from app.db import get_db
from app.event_lifecycle import RETENTION_DAYS
from app.models import (CancelNotice, Event, EventDetails, EventStatus, EventType, Guest, Invitation, Lead, Location, Module, Quotation, RsvpStatus, SurveyResponse, Tenant, WaContact)
from app.routers.guest_tools import not_found, share_event
from app.routers.whatsapp import signed_body
from app.routers.whatsapp_portal import contacts_of, phone_of

internal = APIRouter(prefix="/api/v1/internal/whatsapp", include_in_schema=False)
SEND_DAYS = timedelta(days=2)  # §5.4: una encuesta más vieja ya no sale
COMMENT_HOURS = timedelta(hours=24)
RETENTION_BATCH = 20


EVENT_PHRASE = {EventType.BODA: "la boda", EventType.XV_ANOS: "la fiesta de XV años", EventType.CORPORATIVO: "el evento corporativo",
                EventType.ANIVERSARIO: "el aniversario"}


def event_phrase(event: Event, host_names: str | None) -> str:
    """C05: "la boda de Camila y Andrés". Sin los datos del evento (P-44) queda su título."""
    return f"{EVENT_PHRASE.get(event.event_type, 'el evento')} de {host_names}" if host_names else f"el evento «{event.title}»"


def _lead_of(db: Session, event: Event) -> Lead:
    return db.scalar(select(Lead).join(Quotation, Quotation.lead_id == Lead.id).where(Quotation.id == event.quotation_id))


def _surveyed_guests(db: Session, event: Event, host_phone: str) -> list[uuid.UUID]:
    """Q13: las filas confirmadas con teléfono; si el anfitrión también es invitado, solo recibe la suya."""
    return list(db.scalars(select(Guest.id).where(Guest.event_id == event.id, Guest.rsvp_status == RsvpStatus.CONFIRMED,
                                                  Guest.phone.is_not(None), Guest.phone != host_phone)))


def expected_recipients(db: Session, event: Event) -> int:
    return 1 + len(_surveyed_guests(db, event, phone_of(db, _lead_of(db, event))))


def survey_phase(event: Event, now) -> str:
    """Para A10: sin cerrar, programada, saliendo o ya fuera de sus 2 días."""
    if event.survey_due_at is None:
        return "UNSCHEDULED"
    if now < event.survey_due_at:
        return "SCHEDULED"
    return "SENDING" if now < event.survey_due_at + SEND_DAYS else "EXPIRED"


def _create_due_rows(db: Session, now) -> None:
    has_rows = select(SurveyResponse.id).where(SurveyResponse.event_id == Event.id).exists()
    for event, tenant in db.execute(select(Event, Tenant).join(Tenant, Tenant.id == Event.tenant_id).where(
            Event.status == EventStatus.CLOSED, Event.survey_due_at <= now, Event.survey_due_at > now - SEND_DAYS,
            Event.guest_data_purged_at.is_(None), ~has_rows)).all():
        if Module.WHATSAPP_INVITADOS.value not in modules.effective(tenant):
            continue
        guests = _surveyed_guests(db, event, phone_of(db, _lead_of(db, event)))
        db.execute(pg_insert(SurveyResponse).values([{"id": uuid.uuid4(), "tenant_id": event.tenant_id, "event_id": event.id, "guest_id": g}
                                                     for g in (None, *guests)]).on_conflict_do_nothing())
    db.commit()


def _due(db: Session, model, query, order: tuple, now) -> list:
    """Filas (mensaje, evento, invitado, datos del evento, recinto) por salir, un salón por turno."""
    turn = outgoing.due_ids(db, model, query, order, now)
    return db.execute(select(model, Event, Guest, EventDetails.host_names, Location.name).join(turn, turn.c.id == model.id)
                      .join(Event, Event.id == model.event_id).join(Location, Location.id == Event.location_id)
                      .outerjoin(EventDetails, EventDetails.event_id == Event.id).outerjoin(Guest, Guest.id == model.guest_id)
                      .order_by(turn.c.turn, model.tenant_id)).all()


@internal.post("/surveys/due")
async def surveys_due(request: Request, db: Session = Depends(get_db)):
    """Las encuestas por salir, primero la del anfitrión (Q37). Dos ticks pueden recibir la misma; authorize-send deja salir una."""
    await signed_body(request)
    now = clock.now_utc()
    _create_due_rows(db, now)
    query = (select(SurveyResponse).join(Event, Event.id == SurveyResponse.event_id).outerjoin(Guest, Guest.id == SurveyResponse.guest_id)
             .where(Event.status == EventStatus.CLOSED, Event.survey_due_at <= now, Event.survey_due_at > now - SEND_DAYS,
                    or_(SurveyResponse.guest_id.is_(None), Guest.phone.is_not(None))))
    items = []
    for survey, event, guest, hosts, location in _due(db, SurveyResponse, query, (SurveyResponse.guest_id.is_not(None), Event.survey_due_at, SurveyResponse.id), now):
        lead = _lead_of(db, event) if guest is None else None
        items.append({"survey_id": str(survey.id), "tenant_id": str(event.tenant_id), "phone": guest.phone if guest else phone_of(db, lead),
                      "vars": {"name": guest.first_name if guest else lead.first_name, "event": event_phrase(event, hosts), "location": location}})
    return {"items": items}


@internal.post("/cancel-notices/due")
async def cancel_notices_due(request: Request, db: Session = Depends(get_db)):
    """P-42: los avisos de cancelación a invitados que faltan. Después de la fecha del evento ya no se mandan."""
    await signed_body(request)
    now = clock.now_utc()
    query = (select(CancelNotice).join(Event, Event.id == CancelNotice.event_id).join(Tenant, Tenant.id == Event.tenant_id)
             .join(Guest, Guest.id == CancelNotice.guest_id)
             .where(Event.status == EventStatus.CANCELLED, Event.event_date >= _today(now), Guest.phone.is_not(None)))
    return {"items": [{"notice_id": str(notice.id), "tenant_id": str(event.tenant_id), "phone": guest.phone,
                       "vars": {"name": guest.first_name, "event": event_phrase(event, hosts), "event_date": event.event_date.isoformat(),
                                "location": location, "detail": "Si tienes dudas, escribe al salón."}}
                      for notice, event, guest, hosts, location in _due(db, CancelNotice, query, (Event.event_date, CancelNotice.id), now)]}


async def _failed(db: Session, request: Request, model, row_id: uuid.UUID) -> dict:
    body = await signed_body(request)
    row = db.scalar(select(model).where(model.id == row_id, model.tenant_id == uuid.UUID(str(body["tenant_id"]))).with_for_update())
    if row is not None and getattr(row, "salon", None) is None:  # si ya calificó, sí le llegó
        outgoing.failed(db, row)
    db.commit()
    return {"ok": True}


@internal.post("/surveys/{survey_id}/failed")
async def survey_failed(survey_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    return await _failed(db, request, SurveyResponse, survey_id)


@internal.post("/cancel-notices/{notice_id}/failed")
async def cancel_notice_failed(notice_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    return await _failed(db, request, CancelNotice, notice_id)


def _belongs_to(db: Session, survey: SurveyResponse, event: Event, phone: str) -> bool:
    if survey.guest_id is not None:
        return db.scalar(select(Guest.phone).where(Guest.id == survey.guest_id)) == phone
    lead = _lead_of(db, event)
    return phone == lead.phone or phone in {c.phone for c in contacts_of(db, lead)}


def _open_survey(db: Session, tenant_id: uuid.UUID, survey_id: uuid.UUID, phone: str) -> SurveyResponse:
    """La fila bajo candado, solo si es de ese salón y de ese teléfono, con el evento cerrado y sin borrar (P-45)."""
    survey = db.scalar(select(SurveyResponse).where(SurveyResponse.id == survey_id).with_for_update())
    if survey is None or survey.tenant_id != tenant_id:
        raise not_found("Encuesta no encontrada")
    event = share_event(db, survey.event_id)
    if event.status != EventStatus.CLOSED or event.guest_data_purged_at or not _belongs_to(db, survey, event, phone):
        raise not_found("Encuesta no encontrada")
    return survey


def _row(survey: SurveyResponse, now) -> survey_flow.SurveyRow:
    in_time = survey.rated_at is None or survey.rated_at > now - COMMENT_HOURS
    return survey_flow.SurveyRow(survey.salon, survey.banquet, survey.service, asks_comment=survey.comment_at is None and in_time)


@internal.post("/surveys/tap")
async def survey_tap(request: Request, db: Session = Depends(get_db)):
    """`{tenant_id, phone, tap}`: la fila debe ser de ese tenant y de ese teléfono, con el evento cerrado y sin borrar (P-45)."""
    body = await signed_body(request)
    try:
        tap = survey_flow.parse_tap(str(body.get("tap", "")))
        tenant_id = uuid.UUID(str(body["tenant_id"]))
    except (ValueError, KeyError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Toque inválido")
    survey = _open_survey(db, tenant_id, tap.survey_id, str(body.get("phone", "")))
    row = _row(survey, clock.now_utc())
    new, message = survey_flow.apply_tap(row, tap)
    survey.salon, survey.banquet, survey.service = new.salon, new.banquet, new.service
    if new.pending is None and survey.rated_at is None:
        survey.rated_at = clock.now_utc()
    db.commit()
    return {"survey_id": str(survey.id), "message": message}


@internal.post("/surveys/comment")
async def survey_comment(request: Request, db: Session = Depends(get_db)):
    """`{tenant_id, phone, survey_id, text}`: el broker lo manda cuando lo último que escribió el salón fue esa encuesta. Es el
    comentario si no había otro y no han pasado 24 h de la tercera calificación. 404: el broker sigue su ruta (Q9)."""
    body = await signed_body(request)
    text = str(body.get("text") or "").strip()[:survey_flow.COMMENT_MAX]
    if not text:
        raise not_found("Sin comentario")
    survey = _open_survey(db, uuid.UUID(str(body["tenant_id"])), uuid.UUID(str(body["survey_id"])), str(body.get("phone", "")))
    row = _row(survey, clock.now_utc())
    if not row.asks_comment and survey.comment != text:  # el mismo texto otra vez: un reintento del broker
        raise not_found("La encuesta ya no espera comentario")
    if survey.comment_at is None:
        survey.comment, survey.comment_at = text, clock.now_utc()
    db.commit()
    return {"survey_id": str(survey.id), "message": survey_flow.comment_reply(survey.id, row)}


# ---------- P-45 ----------
def _today(now):
    """El día de hoy en la zona del salón, para comparar en SQL con events.event_date (pide el join con Tenant)."""
    return cast(func.timezone(func.coalesce(Tenant.timezone, clock.DEFAULT_TIMEZONE), literal(now)), Date)


def _purgeable(now):
    """§4.2: CLOSED o CANCELLED, 90 días después de la fecha del evento en la zona del salón (Q36) y, si se cerró, con la encuesta terminada."""
    return (Event.guest_data_purged_at.is_(None), Event.event_date + RETENTION_DAYS <= _today(now),
            or_(Event.status == EventStatus.CANCELLED,
                (Event.status == EventStatus.CLOSED) & (Event.survey_due_at + COMMENT_HOURS <= now)))


def _deletable_phones(db: Session, event: Event, batch: list[uuid.UUID]) -> list[str]:
    """Los teléfonos cuya conversación se puede borrar: ni de un lead del salón (Q35) ni de un invitado de otro evento que
    conserva sus datos (B9). `batch` son los eventos que salen en esta misma vuelta: ya no protegen a nadie."""
    tid, other, other_guest = event.tenant_id, aliased(Event), aliased(Guest)
    protected = (select(Lead.phone).where(Lead.tenant_id == tid)
                 .union(select(WaContact.phone).where(WaContact.tenant_id == tid, WaContact.lead_id.is_not(None)),
                        select(other_guest.phone).join(other, other.id == other_guest.event_id).where(
                            other.tenant_id == tid, other.id.not_in(batch), other.guest_data_purged_at.is_(None), other_guest.phone.is_not(None))))
    return list(db.scalars(select(Guest.phone).where(Guest.event_id == event.id, Guest.phone.is_not(None), Guest.phone.not_in(protected))))


@internal.post("/retention/due")
async def retention_due(request: Request, db: Session = Depends(get_db)):
    """P-45 · fase 1: qué conversaciones borra el broker y hasta qué hora (los mensajes posteriores al corte se quedan)."""
    await signed_body(request)
    now = clock.now_utc()
    events = db.scalars(select(Event).join(Tenant, Tenant.id == Event.tenant_id).where(*_purgeable(now)).order_by(Event.event_date, Event.id)
                        .limit(RETENTION_BATCH).with_for_update(of=Event, skip_locked=True)).all()
    batch = [e.id for e in events]
    out = [{"event_id": str(e.id), "tenant_id": str(e.tenant_id), "cutoff": now.isoformat(), "phones": _deletable_phones(db, e, batch)} for e in events]
    db.commit()
    return {"events": out}


@internal.post("/retention/{event_id}/done")
async def retention_done(event_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    """P-45 · fase 3: teléfonos, alergias y comentarios a NULL (Q34); el nombre se conserva. Repetirla no cambia nada."""
    await signed_body(request)
    now = clock.now_utc()
    event = db.scalar(select(Event).join(Tenant, Tenant.id == Event.tenant_id).where(Event.id == event_id, *_purgeable(now)).with_for_update(of=Event))
    if event is None:
        return {"purged": False}
    guests = select(Guest.id).where(Guest.event_id == event.id)
    db.execute(update(Invitation).where(Invitation.guest_id.in_(guests)).values(whatsapp_msg_id=None))
    db.execute(update(Guest).where(Guest.event_id == event.id).values(phone=None, allergies=None))
    db.execute(update(SurveyResponse).where(SurveyResponse.event_id == event.id).values(comment=None))
    event.guest_data_purged_at = now
    db.commit()
    return {"purged": True}
