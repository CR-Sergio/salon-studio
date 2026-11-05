"""CRM de Leads · SRS §3 (pipeline Kanban), §4 LEADS, §5 POST /api/v1/crm/leads · DEC etapas, P-1, P-6."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import EventType, Lead, LeadSource, LeadStage, Location, User
from app.schemas import LeadCreate, LeadFields, LeadOut, LeadUpdate, LeadWriteOut, StageUpdate
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1/crm/leads", tags=["CRM"])


def _get_lead(db: Session, user: User, lead_id: uuid.UUID) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.tenant_id == user.tenant_id))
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


def _with_duplicates(db: Session, lead: Lead) -> LeadWriteOut:
    dups = db.scalars(select(Lead).where(Lead.tenant_id == lead.tenant_id, Lead.phone == lead.phone, Lead.id != lead.id)).all()
    return LeadWriteOut.model_validate(lead).model_copy(update={"possible_duplicates": dups})


def _check_refs(db: Session, user: User, data: dict) -> None:
    """Las referencias (responsable, recinto) deben ser del mismo tenant."""
    if data.get("assigned_user_id") and not db.scalar(
        select(User.id).where(User.id == data["assigned_user_id"], User.tenant_id == user.tenant_id)
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El responsable no existe en este tenant")
    if data.get("preferred_location_id") and not db.scalar(
        select(Location.id).where(Location.id == data["preferred_location_id"], Location.tenant_id == user.tenant_id)
    ):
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
    db.commit()
    db.refresh(lead)
    return _with_duplicates(db, lead)


@router.get("", response_model=list[LeadOut], summary="Lista los leads del tenant (Kanban, A02)")
def list_leads(
    stage: LeadStage | None = None,
    event_type: EventType | None = None,
    source: LeadSource | None = None,
    assigned_user_id: uuid.UUID | None = None,
    q: str | None = None,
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
    return db.scalars(query.order_by(Lead.updated_at.desc())).all()


@router.get("/{lead_id}", response_model=LeadOut, summary="Detalle de un lead")
def get_lead(lead_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _get_lead(db, user, lead_id)


@router.patch("/{lead_id}", response_model=LeadWriteOut, summary="Edita los datos de un lead (no su etapa)")
def update_lead(lead_id: uuid.UUID, body: LeadUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _editable(_get_lead(db, user, lead_id))
    data = _lead_data(body, exclude_unset=True)
    for required in ("first_name", "phone"):
        if required in data and data[required] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{required} no puede quedar vacío")
    _check_refs(db, user, data)
    for key, value in data.items():
        setattr(lead, key, value)
    db.commit()
    db.refresh(lead)
    return _with_duplicates(db, lead)


@router.patch("/{lead_id}/stage", response_model=LeadOut, summary="Mueve el lead de etapa en el Kanban")
def update_stage(lead_id: uuid.UUID, body: StageUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = _editable(_get_lead(db, user, lead_id))
    # DEC P-6 · Operativo §2.3: a WON solo se llega al registrar el anticipo (Sprint 4)
    if body.stage == LeadStage.WON and lead.stage != LeadStage.WON:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un lead se gana al registrar el anticipo, no se mueve a mano")
    if lead.stage == LeadStage.WON and body.stage != LeadStage.WON:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un lead ganado ya es un evento confirmado")
    lead.stage = body.stage
    db.commit()
    db.refresh(lead)
    return lead


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archiva un lead (solo ADMIN). No se borra: se conserva el historial comercial (Operativo §2.6)",
)
def archive_lead(lead_id: uuid.UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    lead = _get_lead(db, user, lead_id)
    if lead.archived_at is None:
        lead.archived_at = datetime.now(timezone.utc)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
