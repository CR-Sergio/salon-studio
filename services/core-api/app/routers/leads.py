"""CRM de Leads · SRS §3 (pipeline Kanban), §4 LEADS, §5 POST /api/v1/crm/leads · DEC etapas, P-1, P-6.

Sprint 2: citas (APPOINTMENTS, Operativo §2.1) y bitácora (LEAD_ACTIVITIES, A03 · Operativo §2.6).
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import clock
from app.activity import PHONE_EDITED, log
from app.agenda import lock_lead_holds, release_holds
from app.db import get_db
from app.models import (
    WaContact,
    Appointment, AppointmentStatus, Event, EventStatus, EventType, Lead, LeadActivity, LeadSource, LeadStage, Location, Quotation,
    QuotationStatus, User, UserRole,
)
from app.schemas import (
    ActivityOut,
    AppointmentIn,
    AppointmentOut,
    AppointmentUpdate,
    LeadCreate,
    LeadEvent,
    LeadFields,
    LeadOut,
    LeadUpdate,
    PlainText,
    LeadWriteOut,
    StageUpdate,
)
from app.security import admin_user, crm_user
from app.tenant_settings import settings_of, stage_labels_of
from app.waiting import waiting_leads

router = APIRouter(prefix="/api/v1/crm/leads", tags=["CRM"])

FIELD_LABEL = {
    "first_name": "nombre", "last_name": "apellido", "phone": "teléfono", "email": "correo", "budget": "presupuesto",
    "event_type": "tipo de evento", "tentative_date": "fecha tentativa", "guest_count": "invitados",
    "preferred_location_id": "recinto preferido", "source": "canal de origen", "assigned_user_id": "responsable",
    "score": "puntuación", "next_action": "próxima acción", "ambiance_preferences": "preferencias de ambientación",
}


def _get_lead(db: Session, user: User, lead_id: uuid.UUID, lock: bool = False) -> Lead:
    query = select(Lead).where(Lead.id == lead_id, Lead.tenant_id == user.tenant_id)
    lead = db.scalar(query.with_for_update(key_share=True) if lock else query)
    if lead is None:  # 404 también si es de otro tenant: no se revela que existe
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead no encontrado")
    return lead


def _editable(lead: Lead) -> Lead:
    if lead.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El lead está archivado; solo se puede consultar")
    return lead


def _lead_data(body: LeadFields, **dump) -> dict:
    data = body.model_dump(**dump)
    if body.ambiance_preferences is not None:  # JSONB: uuid y enums como texto
        data["ambiance_preferences"] = body.ambiance_preferences.model_dump(mode="json")
    return data


def _next_appointments(db: Session, leads: list[Lead]) -> dict[uuid.UUID, Appointment]:
    """Próxima cita vigente de cada lead (tarjeta "Cita agendada" de A02), en una sola consulta."""
    if not leads:
        return {}
    rows = db.scalars(
        select(Appointment)
        .where(
            Appointment.lead_id.in_([lead.id for lead in leads]),
            Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED]),
            Appointment.scheduled_at >= datetime.now(timezone.utc),
        )
        .order_by(Appointment.scheduled_at.desc())
    ).all()
    return {a.lead_id: a for a in rows}  # orden descendente: la más próxima queda al final y gana


def latest_events(db: Session, leads: list[Lead]) -> dict[uuid.UUID, Event]:
    """El evento confirmado de cada lead o, si no tiene, el último que se canceló o cerró."""
    rows = db.execute(
        select(Quotation.lead_id, Event)
        .join(Event, Event.quotation_id == Quotation.id)
        .where(Quotation.lead_id.in_([lead.id for lead in leads]))
        .order_by(Event.status == EventStatus.CONFIRMED, Quotation.accepted_at.asc().nulls_first())
    ).all()
    return dict(rows)


def _deposit_quotations(db: Session, leads: list[Lead]) -> dict[uuid.UUID, uuid.UUID]:
    rows = db.execute(
        select(Quotation.lead_id, Quotation.id)
        .outerjoin(Event, Event.quotation_id == Quotation.id)
        .where(Quotation.lead_id.in_([lead.id for lead in leads]), Quotation.status == QuotationStatus.ACCEPTED, Event.id.is_(None))
        .order_by(Quotation.accepted_at)
    ).all()
    return dict(rows)


def _out(db: Session, leads: list[Lead], model=LeadOut) -> list:
    nxt = _next_appointments(db, leads)
    events, deposits = latest_events(db, leads), _deposit_quotations(db, leads)
    query = waiting_leads(db, leads[0].tenant_id) if leads else None
    waiting = set() if query is None else set(db.scalars(query.where(Lead.id.in_([lead.id for lead in leads]))))
    return [
        model.model_validate(lead).model_copy(update={
            "next_appointment": nxt.get(lead.id), "deposit_quotation_id": deposits.get(lead.id),
            "waiting_advisor": lead.id in waiting,
            "event": LeadEvent.model_validate(events[lead.id]) if lead.id in events else None,
        })
        for lead in leads
    ]


def _with_duplicates(db: Session, lead: Lead) -> LeadWriteOut:
    dups = [] if lead.phone is None else db.scalars(select(Lead).where(Lead.tenant_id == lead.tenant_id, Lead.phone == lead.phone, Lead.id != lead.id)).all()
    return _out(db, [lead], LeadWriteOut)[0].model_copy(update={"possible_duplicates": dups})


def _check_refs(db: Session, user: User, data: dict) -> None:
    """Las referencias deben ser del mismo tenant; el responsable, personal del CRM (ADMIN o SALES)."""
    if data.get("assigned_user_id") and not db.scalar(
        select(User.id).where(
            User.id == data["assigned_user_id"],
            User.tenant_id == user.tenant_id,
            User.role.in_((UserRole.ADMIN, UserRole.SALES)),
        )
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El responsable no existe en este tenant")
    for key in ("preferred_location_id", "location_id"):
        if data.get(key) and not db.scalar(select(Location.id).where(Location.id == data[key], Location.tenant_id == user.tenant_id)):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El recinto no existe en este tenant")


@router.post(
    "",
    response_model=LeadWriteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Captura nuevo lead vinculando preferencias de ambientación y presupuesto",  # texto exacto del SRS §5
)
def create_lead(body: LeadCreate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    data = _lead_data(body)
    _check_refs(db, user, data)
    lead = Lead(**data, tenant_id=user.tenant_id, stage=LeadStage.NEW)  # SRS §4: entra en NEW
    db.add(lead)
    db.flush()
    log(db, lead, user, "CREATED", "Registró el lead en el CRM")
    db.commit()
    db.refresh(lead)
    return _with_duplicates(db, lead)


@router.get("", response_model=list[LeadOut], summary="Lista los leads del tenant (Kanban, A02)")
def list_leads(
    stage: LeadStage | None = None,
    event_type: EventType | None = None,
    source: LeadSource | None = None,
    assigned_user_id: uuid.UUID | None = None,
    q: PlainText | None = None,
    user: User = Depends(crm_user),
    db: Session = Depends(get_db),
):
    query = select(Lead).where(Lead.tenant_id == user.tenant_id, Lead.archived_at.is_(None))  # archivados fuera del Kanban
    if stage:
        query = query.where(Lead.stage == stage)
    if event_type:
        query = query.where(Lead.event_type == event_type)
    if source:
        query = query.where(Lead.source == source)
    if assigned_user_id:
        query = query.where(Lead.assigned_user_id == assigned_user_id)
    if q:
        like = f"%{q}%"
        query = query.where(or_(Lead.first_name.ilike(like), Lead.last_name.ilike(like), Lead.phone.ilike(like)))
    return _out(db, db.scalars(query.order_by(Lead.updated_at.desc())).all())


@router.get("/{lead_id}", response_model=LeadOut, summary="Detalle de un lead (incluye archivados)")
def get_lead(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _out(db, [_get_lead(db, user, lead_id)])[0]


@router.patch("/{lead_id}", response_model=LeadWriteOut, summary="Edita los datos de un lead (no su etapa)")
def update_lead(lead_id: uuid.UUID, body: LeadUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _editable(_get_lead(db, user, lead_id))
    data = _lead_data(body, exclude_unset=True)
    for required in ("first_name", "phone"):
        if required in data and data[required] is None and getattr(lead, required) is not None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"El {FIELD_LABEL.get(required, required)} no puede quedar vacío")
    _check_refs(db, user, data)
    changed = [k for k, v in data.items() if getattr(lead, k) != v]
    for key, value in data.items():
        setattr(lead, key, value)
    if "phone" in changed:  # un envío al número mal capturado no es una conversación: quien lo tiene no es este cliente
        db.execute(update(WaContact).where(WaContact.tenant_id == lead.tenant_id, WaContact.lead_id == lead.id, WaContact.last_inbound_at.is_(None),
                                           WaContact.phone.is_not(None), WaContact.phone != lead.phone).values(lead_id=None))
    if changed:
        log(db, lead, user, PHONE_EDITED if "phone" in changed else "UPDATED", "Editó " + ", ".join(FIELD_LABEL.get(k, k) for k in changed))
    db.commit()
    db.refresh(lead)
    return _with_duplicates(db, lead)


@router.patch("/{lead_id}/stage", response_model=LeadOut, summary="Mueve el lead de etapa en el Kanban")
def update_stage(lead_id: uuid.UUID, body: StageUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    # Con candado: si un anticipo está ganando al lead, se espera y se decide con la etapa nueva
    lead = _editable(_get_lead(db, user, lead_id, lock=True))
    # DEC P-6 · Operativo §2.3: a WON solo se llega al registrar el anticipo (Sprint 4)
    if body.stage == LeadStage.WON and lead.stage != LeadStage.WON:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un lead se gana al registrar el anticipo, no se mueve a mano")
    if lead.stage == LeadStage.WON and body.stage != LeadStage.WON:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un lead ganado ya es un evento confirmado")
    if lead.stage != body.stage:
        stages = stage_labels_of(settings_of(db, lead.tenant_id))
        log(db, lead, user, "STAGE_CHANGED", f"Movió de {stages[lead.stage.value]} a {stages[body.stage.value]}")
        lead.stage = body.stage
    db.commit()
    db.refresh(lead)
    return _out(db, [lead])[0]


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archiva un lead (solo ADMIN). No se borra: se conserva el historial comercial (Operativo §2.6)",
)
def archive_lead(lead_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    lead = _get_lead(db, user, lead_id)
    # Primero sus cotizaciones, como `register_payment` y `hold_date`: un cobro o apartado en curso termina antes
    db.execute(select(Quotation.id).where(Quotation.lead_id == lead.id).order_by(Quotation.id).with_for_update())
    lock_lead_holds(db, lead.id)
    db.refresh(lead)  # pudo archivarlo otro mientras se esperaba
    if lead.archived_at is None:
        release_holds(db, lead, user, "al archivar el lead")
        lead.archived_at = datetime.now(timezone.utc)
        log(db, lead, user, "ARCHIVED", "Archivó el lead")
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Citas (APPOINTMENTS) · Operativo §2.1 "Agendamiento de cita" · A03 ----------
_APPOINTMENT_STATUS_ES = {"SCHEDULED": "Programada", "CONFIRMED": "Confirmada", "DONE": "Realizada", "CANCELLED": "Cancelada"}


def _when(db: Session, appt: Appointment) -> str:
    return appt.scheduled_at.astimezone(clock.tenant_zone(db, appt.tenant_id)).strftime("%d/%m/%Y %H:%M")


@router.get("/{lead_id}/appointments", response_model=list[AppointmentOut], summary="Citas y degustaciones del lead")
def list_appointments(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _get_lead(db, user, lead_id)
    return db.scalars(select(Appointment).where(Appointment.lead_id == lead.id).order_by(Appointment.scheduled_at)).all()


@router.post("/{lead_id}/appointments", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED, summary="Agenda una cita")
def create_appointment(lead_id: uuid.UUID, body: AppointmentIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _editable(_get_lead(db, user, lead_id))
    data = body.model_dump(exclude_unset=True)
    _check_refs(db, user, data)
    appt = Appointment(**data, lead_id=lead.id, tenant_id=user.tenant_id, created_by=user.id)
    db.add(appt)
    db.flush()
    log(db, lead, user, "APPOINTMENT", f"Agendó «{appt.title}» para el {_when(db, appt)}")
    db.commit()
    db.refresh(appt)
    return appt


@router.patch(
    "/{lead_id}/appointments/{appointment_id}", response_model=AppointmentOut, summary="Reagenda o cambia el estado de una cita"
)
def update_appointment(
    lead_id: uuid.UUID, appointment_id: uuid.UUID, body: AppointmentUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)
):
    lead = _editable(_get_lead(db, user, lead_id))
    appt = db.scalar(select(Appointment).where(Appointment.id == appointment_id, Appointment.lead_id == lead.id))
    if appt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cita no encontrada")
    data = body.model_dump(exclude_unset=True)
    if any(data.get(k) is None for k in {"title", "scheduled_at", "status"} & data.keys()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Título, fecha y estado no pueden quedar vacíos")
    _check_refs(db, user, data)
    for key, value in data.items():
        setattr(appt, key, value)
    db.flush()
    db.refresh(appt)
    log(db, lead, user, "APPOINTMENT", f"Actualizó la cita «{appt.title}» ({_APPOINTMENT_STATUS_ES[appt.status.value]}, {_when(db, appt)})")
    db.commit()
    return appt


# ---------- Bitácora (LEAD_ACTIVITIES) · A03 ----------
@router.get("/{lead_id}/activity", response_model=list[ActivityOut], summary="Bitácora de actividad del lead (más reciente primero)")
def list_activity(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _get_lead(db, user, lead_id)
    query = select(LeadActivity).where(LeadActivity.lead_id == lead.id).order_by(LeadActivity.created_at.desc())
    return db.scalars(query).all()
