"""Sprint 11b · rutas internas firmadas para el tick del broker: encuesta C05 (P-46, Q13, Q37) y borrado P-45 (Q16, Q34-Q36).

El core-api decide a quién le toca y guarda; el broker manda la plantilla y borra las conversaciones, que son suyas.
"""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import Date, cast, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, aliased

from app import clock, modules, survey_flow
from app.db import get_db
from app.event_lifecycle import RETENTION_DAYS
from app.models import (Event, EventStatus, Guest, Invitation, Lead, Location, Module, Quotation, RsvpStatus, SurveyResponse, Tenant, WaContact)
from app.routers.guest_tools import not_found, share_event
from app.routers.whatsapp import signed_body
from app.routers.whatsapp_portal import contacts_of, phone_of

internal = APIRouter(prefix="/api/v1/internal/whatsapp", include_in_schema=False)
SEND_DAYS = timedelta(days=2)  # §5.4: una encuesta más vieja ya no sale
COMMENT_HOURS = timedelta(hours=24)
BATCH = 200
RETENTION_BATCH = 20


def _lead_of(db: Session, event: Event) -> Lead:
    return db.scalar(select(Lead).join(Quotation, Quotation.lead_id == Lead.id).where(Quotation.id == event.quotation_id))


def _surveyed_guests(db: Session, event: Event, host_phone: str) -> list[uuid.UUID]:
    """Q13: las filas confirmadas con teléfono; si el anfitrión también es invitado, solo recibe la suya."""
    return list(db.scalars(select(Guest.id).where(Guest.event_id == event.id, Guest.rsvp_status == RsvpStatus.CONFIRMED,
                                                  Guest.phone.is_not(None), Guest.phone != host_phone)))


def expected_recipients(db: Session, event: Event) -> int:
    return 1 + len(_surveyed_guests(db, event, phone_of(db, _lead_of(db, event))))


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


@internal.post("/surveys/due")
async def surveys_due(request: Request, db: Session = Depends(get_db)):
    """Las encuestas por salir, primero la del anfitrión (Q37). Dos ticks pueden recibir la misma; authorize-send deja salir una."""
    await signed_body(request)
    now = clock.now_utc()
    _create_due_rows(db, now)
    rows = db.execute(select(SurveyResponse, Event, Location.name, Guest, Tenant).join(Event, Event.id == SurveyResponse.event_id)
                      .join(Location, Location.id == Event.location_id).join(Tenant, Tenant.id == Event.tenant_id)
                      .outerjoin(Guest, Guest.id == SurveyResponse.guest_id)
                      .where(SurveyResponse.sent_at.is_(None), SurveyResponse.skipped_at.is_(None), Event.status == EventStatus.CLOSED,
                             Event.survey_due_at <= now, Event.survey_due_at > now - SEND_DAYS,
                             or_(SurveyResponse.guest_id.is_(None), Guest.phone.is_not(None)))
                      .order_by(SurveyResponse.guest_id.is_not(None), Event.survey_due_at, SurveyResponse.id).limit(BATCH)).all()
    items = []
    for survey, event, location, guest, tenant in rows:
        if Module.WHATSAPP_INVITADOS.value not in modules.effective(tenant):
            continue
        lead = _lead_of(db, event) if guest is None else None
        items.append({"survey_id": str(survey.id), "tenant_id": str(event.tenant_id), "phone": guest.phone if guest else phone_of(db, lead),
                      "vars": {"name": guest.first_name if guest else lead.first_name, "event": event.title, "location": location}})
    return {"items": items}


def skip_survey(db: Session, guest: dict) -> None:
    """Q37: el cupo del plan no alcanzó; queda marcada para que A10 la cuente y el tick no la repita."""
    db.execute(update(SurveyResponse).where(SurveyResponse.id == uuid.UUID(str(guest["survey_id"])), SurveyResponse.sent_at.is_(None))
               .values(skipped_at=clock.now_utc()))
    db.commit()


@internal.post("/surveys/{survey_id}/failed")
async def survey_failed(survey_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    """El proveedor falló después de autorizar: se borra sent_at y el siguiente tick la vuelve a intentar (como las invitaciones)."""
    body = await signed_body(request)
    db.execute(update(SurveyResponse).where(SurveyResponse.id == survey_id, SurveyResponse.tenant_id == uuid.UUID(str(body["tenant_id"])),
                                            SurveyResponse.rated_at.is_(None)).values(sent_at=None))
    db.commit()
    return {"ok": True}


def _belongs_to(db: Session, survey: SurveyResponse, event: Event, phone: str) -> bool:
    if survey.guest_id is not None:
        return db.scalar(select(Guest.phone).where(Guest.id == survey.guest_id)) == phone
    lead = _lead_of(db, event)
    return phone == lead.phone or phone in {c.phone for c in contacts_of(db, lead)}


@internal.post("/surveys/tap")
async def survey_tap(request: Request, db: Session = Depends(get_db)):
    """`{tenant_id, phone, tap}`: la fila debe ser de ese tenant y de ese teléfono, con el evento cerrado y sin borrar (P-45)."""
    body = await signed_body(request)
    try:
        tap = survey_flow.parse_tap(str(body.get("tap", "")))
        tenant_id = uuid.UUID(str(body["tenant_id"]))
    except (ValueError, KeyError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Toque inválido")
    survey = db.scalar(select(SurveyResponse).where(SurveyResponse.id == tap.survey_id).with_for_update())
    if survey is None or survey.tenant_id != tenant_id:
        raise not_found("Encuesta no encontrada")
    event = share_event(db, survey.event_id)
    if event.status != EventStatus.CLOSED or event.guest_data_purged_at or not _belongs_to(db, survey, event, str(body.get("phone", ""))):
        raise not_found("Encuesta no encontrada")
    row = survey_flow.SurveyRow(survey.salon, survey.banquet, survey.service)
    new, message = survey_flow.apply_tap(row, tap)
    survey.salon, survey.banquet, survey.service = new.salon, new.banquet, new.service
    if new.complete and survey.rated_at is None:
        survey.rated_at = clock.now_utc()
    db.commit()
    return {"survey_id": str(survey.id), "message": message}


@internal.post("/surveys/comment")
async def survey_comment(request: Request, db: Session = Depends(get_db)):
    """El primer texto en las 24 h después de la tercera calificación es el comentario. 404: el broker sigue su ruta (Q9)."""
    body = await signed_body(request)
    text = str(body.get("text") or "").strip()[:survey_flow.COMMENT_MAX]
    phone, now = str(body.get("phone", "")), clock.now_utc()
    if not text:
        raise not_found("Sin comentario")
    candidates = db.scalars(select(SurveyResponse).outerjoin(Guest, Guest.id == SurveyResponse.guest_id).where(
        or_(Guest.phone == phone, SurveyResponse.guest_id.is_(None)),
        SurveyResponse.tenant_id == uuid.UUID(str(body["tenant_id"])), SurveyResponse.rated_at > now - COMMENT_HOURS,
        or_(SurveyResponse.comment_at.is_(None), SurveyResponse.comment == text))  # el mismo texto otra vez: un reintento del broker
        .order_by(SurveyResponse.rated_at.desc()).with_for_update(of=SurveyResponse))
    for survey in candidates:
        event = share_event(db, survey.event_id)
        if event.guest_data_purged_at is None and _belongs_to(db, survey, event, phone):
            survey.comment, survey.comment_at = text, now
            db.commit()
            return {"survey_id": str(survey.id), "message": {"text": survey_flow.THANKS_TEXT}}
    raise not_found("Sin encuesta que comentar")


# ---------- P-45 ----------
def _purgeable(now):
    """§4.2: CLOSED o CANCELLED, 90 días después de la fecha del evento en la zona del salón (Q36) y, si se cerró, con la encuesta terminada."""
    today = cast(func.timezone(func.coalesce(Tenant.timezone, clock.DEFAULT_TIMEZONE), literal(now)), Date)
    return (Event.guest_data_purged_at.is_(None), Event.event_date + RETENTION_DAYS <= today,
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
