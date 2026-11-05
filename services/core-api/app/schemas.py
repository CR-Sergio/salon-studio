import uuid
from datetime import date, datetime
from decimal import Decimal

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.models import AppointmentStatus, CatalogCategory, ChargeUnit, EventType, LeadSource, LeadStage, LightingPreset, UserRole
from app.phones import to_e164

# DEC: teléfono del lead en E.164 (+52 por defecto) al crear y al editar
Phone = Annotated[str, Field(min_length=7, max_length=40), AfterValidator(to_e164)]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
    full_name: str
    role: UserRole


class AmbiancePreferences(BaseModel):
    """DEC P-19: misma forma que el contrato de SRS §5 /ai/render-decoration (foto y luz opcionales en el lead)."""
    model_config = ConfigDict(extra="forbid")
    location_photo_id: uuid.UUID | None = None
    selected_decoration_ids: list[str]
    lighting_preset: LightingPreset | None = None


# SRS §4 LEADS (first_name, phone, stage, budget) + DEC P-1 / P-19
INT4_MAX = 2_147_483_647  # límite de la columna INTEGER de PostgreSQL


class LeadFields(BaseModel):
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)  # NUMERIC(12,2)
    last_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    event_type: EventType | None = None
    tentative_date: date | None = None
    guest_count: int | None = Field(default=None, ge=0, le=INT4_MAX)
    preferred_location_id: uuid.UUID | None = None
    source: LeadSource | None = None
    assigned_user_id: uuid.UUID | None = None
    score: int | None = Field(default=None, ge=0, le=100)
    next_action: str | None = None
    ambiance_preferences: AmbiancePreferences | None = None


class LeadCreate(LeadFields):
    first_name: str = Field(min_length=1, max_length=200)
    phone: Phone


class LeadUpdate(LeadFields):
    """Sin `stage`: la etapa solo cambia por PATCH /stage (DEC P-6)."""
    first_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: Phone | None = None


class StageUpdate(BaseModel):
    stage: LeadStage


class LeadOut(LeadFields):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    first_name: str
    phone: str
    stage: LeadStage
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    next_appointment: "AppointmentOut | None" = None


class LeadRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    first_name: str
    last_name: str | None
    stage: LeadStage
    archived_at: datetime | None


class LeadWriteOut(LeadOut):
    """Respuesta de alta/edición: avisa (no bloquea) si otro lead del tenant tiene el mismo teléfono (DEC)."""
    possible_duplicates: list[LeadRef] = []


# SRS §5 /api/v1/ai/render-decoration (se implementa en la Fase 2)
class RenderDecorationIn(BaseModel):
    location_photo_id: uuid.UUID
    selected_decoration_ids: list[str]
    lighting_preset: LightingPreset


# ---------- Sprint 2 ----------
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]  # NUMERIC(12,2)
Url = Annotated[str, Field(max_length=2000, pattern=r"^https?://")]


class CatalogItemUpdate(BaseModel):
    """SRS §4 DECORATION_CATALOG (category, item_name, texture_sample_url, unit_price) + DEC P-8."""
    category: CatalogCategory | None = None
    item_name: str | None = Field(default=None, min_length=1, max_length=200)
    texture_sample_url: Url | None = None
    unit_price: Money | None = None
    sku: str | None = Field(default=None, min_length=1, max_length=50)
    charge_unit: ChargeUnit | None = None
    available_in_quoter: bool | None = None


class CatalogItemIn(CatalogItemUpdate):
    category: CatalogCategory
    item_name: str = Field(min_length=1, max_length=200)
    unit_price: Money
    sku: str = Field(min_length=1, max_length=50)
    charge_unit: ChargeUnit
    available_in_quoter: bool = True


class CatalogItemOut(CatalogItemIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    archived_at: datetime | None


class LocationUpdate(BaseModel):
    """SRS §4 LOCATIONS (name, address, geo_coordinates PostGIS) · lat/lng se guardan como POINT 4326."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    # DEC: aforos (Operativo §1.1, §3.1) y medidas métricas (Operativo §2.4)
    banquet_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)
    cocktail_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)
    area_m2: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    length_m: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    width_m: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)


class LocationIn(LocationUpdate):
    name: str = Field(min_length=1, max_length=200)


class LocationOut(LocationIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class AppointmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    scheduled_at: datetime | None = None
    status: AppointmentStatus | None = None
    location_id: uuid.UUID | None = None
    notes: str | None = None


class AppointmentIn(AppointmentUpdate):
    title: str = Field(min_length=1, max_length=200)
    scheduled_at: datetime


class AppointmentOut(AppointmentIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    lead_id: uuid.UUID
    status: AppointmentStatus


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    description: str
    user_id: uuid.UUID | None
    created_at: datetime


LeadOut.model_rebuild()
LeadWriteOut.model_rebuild()
