"""Modelo de datos · SRS §4 (Esquema v5.0) + extensiones aprobadas en docs/DECISIONES.md.

Las 10 tablas del SRS conservan exactamente sus claves y atributos.
Lo que se agrega está marcado con la decisión que lo respalda.
"""
import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from geoalchemy2 import Geography
from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def fk(target: str, nullable: bool = False) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE" if not nullable else "SET NULL"), nullable=nullable, index=True)


Money = Numeric(12, 2)


# ---------- Enums (SRS §4, §5 + DEC) ----------
class AreaType(str, enum.Enum):  # SRS §4 LOCATION_PHOTOS
    MESAS = "MESAS"
    ENTRADA = "ENTRADA"
    PISTA = "PISTA"


class LeadStage(str, enum.Enum):  # SRS §4 LEADS (NEW/QUALIFIED/WON) + DEC "Etapas del CRM"
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    APPOINTMENT = "APPOINTMENT"
    PROPOSAL_SENT = "PROPOSAL_SENT"
    QUALIFIED = "QUALIFIED"
    WON = "WON"
    LOST = "LOST"


class LightingPreset(str, enum.Enum):  # SRS §5 /ai/render-decoration
    WARM = "WARM"
    AMBER = "AMBER"
    RGB_PARTY = "RGB_PARTY"
    NATURAL_DAY = "NATURAL_DAY"


class UserRole(str, enum.Enum):  # Operativo §1.1 · DEC P-3
    ADMIN = "ADMIN"  # Administrador del Salón / Gerente
    SALES = "SALES"  # Ejecutivo de Ventas / Planner
    HOST = "HOST"  # Anfitrión (Cliente Final)


class EventType(str, enum.Enum):  # DEC "Listas cerradas" · LEADS y EVENTS (SRS §4 EVENTS.event_type)
    BODA = "BODA"
    XV_ANOS = "XV_ANOS"
    CORPORATIVO = "CORPORATIVO"
    ANIVERSARIO = "ANIVERSARIO"
    OTRO = "OTRO"


class LeadSource(str, enum.Enum):  # DEC "Listas cerradas" · Operativo §2.1 + extensión
    WHATSAPP = "WHATSAPP"
    WEB = "WEB"
    REDES_SOCIALES = "REDES_SOCIALES"
    REFERIDO = "REFERIDO"
    MANUAL = "MANUAL"


class HoldStatus(str, enum.Enum):  # DEC "DATE_HOLDS"
    ACTIVE = "ACTIVE"  # fecha apartada sin anticipo
    RELEASED = "RELEASED"  # liberada a mano
    CONVERTED = "CONVERTED"  # se pagó el anticipo: ya es EVENT (Operativo §2.3)
    EXPIRED = "EXPIRED"  # venció sin anticipo


class QuotationStatus(str, enum.Enum):  # DEC P-10
    DRAFT = "DRAFT"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"


# ---------- Multi-tenant (DEC "Tablas adicionales") ----------
class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    email: Mapped[str] = mapped_column(String(320), unique=True)  # DEC P-4: correo único global
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- SRS §4 · Esquema v5.0 ----------
class Location(Base):  # SRS §4 LOCATIONS
    __tablename__ = "locations"
    __table_args__ = (Index("ix_locations_geo_coordinates", "geo_coordinates", postgresql_using="gist"),)
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    geo_coordinates = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC P-2


class LocationPhoto(Base):  # SRS §4 LOCATION_PHOTOS
    __tablename__ = "location_photos"
    id: Mapped[uuid.UUID] = pk()
    location_id: Mapped[uuid.UUID] = fk("locations.id")
    area_type: Mapped[AreaType] = mapped_column(Enum(AreaType, name="area_type"))
    raw_photo_url: Mapped[str] = mapped_column(Text)
    depth_map_url: Mapped[str | None] = mapped_column(Text)


class DecorationCatalog(Base):  # SRS §4 DECORATION_CATALOG
    __tablename__ = "decoration_catalog"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    category: Mapped[str] = mapped_column(String(100))
    item_name: Mapped[str] = mapped_column(String(200))
    texture_sample_url: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Money)


class Lead(Base):  # SRS §4 LEADS
    __tablename__ = "leads"
    __table_args__ = (Index("ix_leads_tenant_phone", "tenant_id", "phone"),)  # DEC: duplicados y bot de WhatsApp (Fase 3)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    first_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(40))  # E.164 (DEC)
    stage: Mapped[LeadStage] = mapped_column(Enum(LeadStage, name="lead_stage"), default=LeadStage.NEW, server_default=LeadStage.NEW.value)
    budget: Mapped[Decimal | None] = mapped_column(Money)
    # DEC P-1: campos extra que piden el Kanban (A02), la ficha (A03) y Operativo §2.1
    last_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    event_type: Mapped[EventType | None] = mapped_column(Enum(EventType, name="event_type"))
    tentative_date: Mapped[date | None] = mapped_column(Date)
    guest_count: Mapped[int | None] = mapped_column(Integer)
    preferred_location_id: Mapped[uuid.UUID | None] = fk("locations.id", nullable=True)
    source: Mapped[LeadSource | None] = mapped_column(Enum(LeadSource, name="lead_source"))
    assigned_user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    score: Mapped[int | None] = mapped_column(Integer)  # DEC P-5: manual en la Fase 1
    next_action: Mapped[str | None] = mapped_column(Text)
    # SRS §5 POST /crm/leads "vinculando preferencias de ambientación" · forma de DEC P-19 (schemas.AmbiancePreferences)
    ambiance_preferences: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # DEC: archivado, Operativo §2.6


class Quotation(Base):  # SRS §4 QUOTATIONS
    __tablename__ = "quotations"
    id: Mapped[uuid.UUID] = pk()
    lead_id: Mapped[uuid.UUID] = fk("leads.id")
    quote_number: Mapped[str] = mapped_column(String(50))
    subtotal: Mapped[Decimal] = mapped_column(Money, default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    total: Mapped[Decimal] = mapped_column(Money, default=0)
    status: Mapped[QuotationStatus] = mapped_column(Enum(QuotationStatus, name="quotation_status"), default=QuotationStatus.DRAFT)


class AIRenderCache(Base):  # SRS §4 AI_RENDER_CACHE
    __tablename__ = "ai_render_cache"
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    selected_items_json: Mapped[dict] = mapped_column(JSONB)
    rendered_image_url: Mapped[str | None] = mapped_column(Text)
    generation_time_ms: Mapped[int | None] = mapped_column(Integer)


def fk_restrict(target: str) -> Mapped:
    """FK que impide borrar el padre (un recinto con eventos o apartados no se borra)."""
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="RESTRICT"), index=True)


class Event(Base):  # SRS §4 EVENTS
    __tablename__ = "events"
    # DEC: un recinto no puede tener dos eventos el mismo día (Operativo §2.1, §2.3)
    __table_args__ = (UniqueConstraint("location_id", "event_date", name="uq_events_location_date"),)
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    title: Mapped[str] = mapped_column(String(200))
    event_type: Mapped[EventType | None] = mapped_column(Enum(EventType, name="event_type"))
    event_date: Mapped[date] = mapped_column(Date)
    max_capacity: Mapped[int | None] = mapped_column(Integer)
    location_id: Mapped[uuid.UUID] = fk_restrict("locations.id")  # DEC
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC


class DateHold(Base):  # DEC "Apartado tentativo (48 h)" · Operativo §2.3
    __tablename__ = "date_holds"
    # Un solo apartado vigente por recinto y fecha
    __table_args__ = (
        Index("uq_date_holds_active", "location_id", "hold_date", unique=True, postgresql_where=text("status = 'ACTIVE'")),
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    location_id: Mapped[uuid.UUID] = fk_restrict("locations.id")
    lead_id: Mapped[uuid.UUID] = fk("leads.id")
    hold_date: Mapped[date] = mapped_column(Date)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[HoldStatus] = mapped_column(Enum(HoldStatus, name="hold_status"), default=HoldStatus.ACTIVE, server_default=HoldStatus.ACTIVE.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Guest(Base):  # SRS §4 GUESTS
    __tablename__ = "guests"
    id: Mapped[uuid.UUID] = pk()
    event_id: Mapped[uuid.UUID] = fk("events.id")
    first_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))
    rsvp_status: Mapped[str | None] = mapped_column(String(30))  # valores: Fase 3
    selected_menu: Mapped[str | None] = mapped_column(String(100))
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # FK a mesas cuando exista TABLES (Fase 4)


class Invitation(Base):  # SRS §4 INVITATIONS
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = pk()
    guest_id: Mapped[uuid.UUID] = fk("guests.id")
    qr_code_hash: Mapped[str] = mapped_column(String(128), unique=True)
    whatsapp_msg_id: Mapped[str | None] = mapped_column(String(200))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BusinessRules(Base):  # SRS §4 BUSINESS_RULES
    __tablename__ = "business_rules"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    deposit_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    cancellation_policy_json: Mapped[dict | None] = mapped_column(JSONB)
