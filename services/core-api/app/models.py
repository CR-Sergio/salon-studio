"""Modelo de datos · SRS §4 (Esquema v5.0) + extensiones aprobadas en docs/DECISIONES.md.

Las 10 tablas del SRS conservan exactamente sus claves y atributos.
Lo que se agrega está marcado con la decisión que lo respalda.
"""
import enum
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, Integer, LargeBinary, Numeric,
                        SmallInteger, String, Text, Time, UniqueConstraint, func, or_, text, false)
from sqlalchemy import cast
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column


class Base(DeclarativeBase):
    pass


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def fk(target: str, nullable: bool = False) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE" if not nullable else "SET NULL"), nullable=nullable, index=True)


Money = Numeric(12, 2)
EMBEDDING_DIM = 768  # SigLIP base (google/siglip-base-patch16-224), DEC P-27/P-31


# ---------- Enums (SRS §4, §5 + DEC) ----------
class AreaType(str, enum.Enum):  # SRS §4 LOCATION_PHOTOS (MESAS/ENTRADA/PISTA) + DEC P-28 (JARDIN)
    MESAS = "MESAS"
    ENTRADA = "ENTRADA"
    PISTA = "PISTA"
    JARDIN = "JARDIN"  # P-28: "Jardines y Zonas Exteriores" (SRS §2.1, A05 "Jardín")


class PhotoStatus(str, enum.Enum):  # DEC P-27: pre-proceso de la foto (Plan Fase 2, Sprint 5)
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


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
    PLATFORM_OWNER = "PLATFORM_OWNER"  # DEC 06/11/2026: dueño de la plataforma, sin salón


class Module(str, enum.Enum):  # DEC 06/11/2026 "Módulos contratables" · fases del SRS §6
    CORE = "CORE"  # Fase 1, siempre activo
    AMBIENTACION_IA = "AMBIENTACION_IA"  # Fase 2
    WHATSAPP_COMERCIAL = "WHATSAPP_COMERCIAL"  # Fase 3
    WHATSAPP_INVITADOS = "WHATSAPP_INVITADOS"  # Fases 3-4: invitaciones, RSVP, bot de dudas, pase QR
    CROQUIS_2D = "CROQUIS_2D"  # Fase 4
    CHECKIN_QR = "CHECKIN_QR"  # Fase 4


class AiProvider(str, enum.Enum):  # DEC P-22: procesamientos de IA intercambiables
    LOCAL = "LOCAL"
    CLOUD_RUNPOD = "CLOUD_RUNPOD"


class AiJobKind(str, enum.Enum):
    PREPROCESS = "PREPROCESS"  # pasos 1 y 2 del SRS §2.3 al subir una foto
    RENDER_PREVIEW = "RENDER_PREVIEW"  # vista previa (P-23, Sprint 6)
    RENDER_HIGH = "RENDER_HIGH"  # alta calidad (Sprint 7)
    EMBED_ITEM = "EMBED_ITEM"  # textura de un insumo: parche + embedding (Sprint 6, P-27)
    TEST = "TEST"  # "Probar conexión" del panel
    BENCHMARK = "BENCHMARK"  # "Benchmark" del panel


class AiJobStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class UsageKind(str, enum.Enum):  # DEC: consumo por tenant para cobrar
    RENDER = "RENDER"
    WHATSAPP_MESSAGE = "WHATSAPP_MESSAGE"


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


class CatalogCategory(str, enum.Enum):  # DEC "Diseño del Sprint 2" · SRS §2.1, §2.2, P-7
    MANTELERIA_TEXTILES = "MANTELERIA_TEXTILES"
    SILLERIA_MOBILIARIO = "SILLERIA_MOBILIARIO"
    VAJILLA_CRISTALERIA = "VAJILLA_CRISTALERIA"
    DISENO_FLORAL = "DISENO_FLORAL"
    ILUMINACION = "ILUMINACION"
    PISTA_ESCENARIO = "PISTA_ESCENARIO"
    ENTRADA_RECEPCION = "ENTRADA_RECEPCION"
    EXTERIORES = "EXTERIORES"
    RENTA_RECINTO = "RENTA_RECINTO"
    BANQUETE = "BANQUETE"
    BEBIDAS = "BEBIDAS"
    LOGISTICA_PERSONAL = "LOGISTICA_PERSONAL"


class ChargeUnit(str, enum.Enum):  # DEC P-8 + "Unidades de cobro: 6" · A06/A08 · Operativo §3.1
    POR_EVENTO = "POR_EVENTO"
    POR_PERSONA = "POR_PERSONA"
    POR_PIEZA = "POR_PIEZA"
    POR_SERVICIO = "POR_SERVICIO"
    POR_HORA = "POR_HORA"  # horas extra de salón, personal y barra libre
    POR_MESA = "POR_MESA"  # mantelería por mesa


class AppointmentStatus(str, enum.Enum):  # DEC "Diseño del Sprint 2" · Operativo §2.1
    SCHEDULED = "SCHEDULED"
    CONFIRMED = "CONFIRMED"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class PaymentKind(str, enum.Enum):  # DEC "Diseño del Sprint 4" · Operativo §3.1
    DEPOSIT = "DEPOSIT"  # anticipo
    SECOND = "SECOND"  # 2.º pago
    FINAL = "FINAL"  # liquidación
    REFUND = "REFUND"  # P-42: reembolso de un evento cancelado; nunca suma a lo pagado (app.payments)


class EventStatus(str, enum.Enum):  # Q1 (MrM 21/11/2026) · P-42 · Operativo §2.6
    CONFIRMED = "CONFIRMED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class RsvpStatus(str, enum.Enum):  # P-47 · SRS §4 GUESTS.rsvp_status
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    DECLINED = "DECLINED"


class LateTap(str, enum.Enum):  # Q3 · qué tocó el invitado después de la fecha límite (B01 lo muestra)
    CONFIRM = "CONFIRM"
    DECLINE = "DECLINE"
    DISH = "DISH"
    MOVE = "MOVE"


class TableShape(str, enum.Enum):  # Operativo §2.4 "mesas (circulares, rectangulares, VIP)"
    ROUND = "ROUND"
    RECTANGULAR = "RECTANGULAR"
    VIP = "VIP"


class CheckInMethod(str, enum.Enum):  # Fase 4 · D01 (escaneo) y D03 ("Registrar entrada manual")
    QR = "QR"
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
    # DEC 05/11/2026: las fechas de negocio se calculan en la zona del salón (app.clock.tenant_today)
    timezone: Mapped[str] = mapped_column(String(64), server_default="America/Mexico_City")
    # DEC 06/11/2026 · módulos contratados (CORE va implícito) y límites; NULL = sin límite
    modules: Mapped[list] = mapped_column(JSONB, server_default="[]")
    max_renders_month: Mapped[int | None] = mapped_column(Integer)
    max_users: Mapped[int | None] = mapped_column(Integer)
    max_locations: Mapped[int | None] = mapped_column(Integer)
    max_whatsapp_month: Mapped[int | None] = mapped_column(Integer)
    ai_provider_override: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider"))
    # P-41 (Sprint 11): llave Ed25519 del pase QR; la privada cifrada con Fernet, la pública en base64url (32 bytes)
    pass_private_key_enc: Mapped[str | None] = mapped_column(Text)
    pass_public_key: Mapped[str | None] = mapped_column(Text)


class TenantSettings(Base):  # DEC 23/12/2026 "Personalización por empresa"; sin fila = identidad de Salón Studio
    __tablename__ = "tenant_settings"
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True)
    brand_name: Mapped[str | None] = mapped_column(String(60))
    tagline: Mapped[str | None] = mapped_column(String(60))
    primary_color: Mapped[str | None] = mapped_column(String(7))
    dark_color: Mapped[str | None] = mapped_column(String(7))
    logo_png: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_version: Mapped[str | None] = mapped_column(String(16))  # hash del logo: la URL cambia con él
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(200))
    proposal_note: Mapped[str | None] = mapped_column(String(600))  # cierre de la cotización en PDF y B04
    event_types: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # código → {label?, active?}
    stage_labels: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # código → nombre; los códigos no cambian
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TenantConfigChange(Base):  # DEC 23/12/2026: quién cambió qué sección de una empresa
    __tablename__ = "tenant_config_changes"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    sections: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    # DEC 06/11/2026: el PLATFORM_OWNER no pertenece a ningún salón; todos los demás sí
    __table_args__ = (CheckConstraint("(role = 'PLATFORM_OWNER') = (tenant_id IS NULL)", name="ck_users_tenant_por_rol"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)  # DEC P-4: correo único global
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # DEC 12/11/2026 · verificación en dos pasos (TOTP) del PLATFORM_OWNER: secreto cifrado con Fernet, códigos de
    # respaldo como SHA-256 (de un solo uso), último paso aceptado (sin repetir códigos) y bloqueo tras intentos fallidos
    totp_secret_enc: Mapped[str | None] = mapped_column(Text)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    totp_backup_hashes: Mapped[list] = mapped_column(JSONB, server_default="[]")
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    totp_failures: Mapped[int] = mapped_column(Integer, server_default="0")
    totp_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_pending_enc: Mapped[str | None] = mapped_column(Text)  # secreto nuevo hasta confirmarlo (no apaga el activo)
    # Sube al cerrar sesión o al cambiar la verificación: invalida los JWT emitidos antes (claim "sv")
    session_version: Mapped[int] = mapped_column(Integer, server_default="0")


# ---------- SRS §4 · Esquema v5.0 ----------
class Location(Base):  # SRS §4 LOCATIONS
    __tablename__ = "locations"
    __table_args__ = (Index("ix_locations_geo_coordinates", "geo_coordinates", postgresql_using="gist"),)
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    geo_coordinates = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC P-2
    lat = column_property(func.ST_Y(cast(geo_coordinates, Geometry)))
    lng = column_property(func.ST_X(cast(geo_coordinates, Geometry)))
    # DEC: capacidades (Operativo §1.1, §3.1) y medidas métricas reales (Operativo §2.4) · A09
    banquet_capacity: Mapped[int | None] = mapped_column(Integer)
    cocktail_capacity: Mapped[int | None] = mapped_column(Integer)
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    length_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    width_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))


class LocationPhoto(Base):  # SRS §4 LOCATION_PHOTOS
    __tablename__ = "location_photos"
    id: Mapped[uuid.UUID] = pk()
    location_id: Mapped[uuid.UUID] = fk("locations.id")
    area_type: Mapped[AreaType] = mapped_column(Enum(AreaType, name="area_type"))
    raw_photo_url: Mapped[str] = mapped_column(Text)  # s3://bucket/llave (privada; se ve con URL firmada)
    depth_map_url: Mapped[str | None] = mapped_column(Text)  # Z-buffer PNG de 16 bits (SRS §2.3 paso 1)
    # DEC P-27: columnas extra
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    segmentation_url: Mapped[str | None] = mapped_column(Text)  # mapa de etiquetas del paso 2 (Grounding DINO + SAM 2)
    label: Mapped[str | None] = mapped_column(String(120))  # "Cámara: Perspectiva Central 01" (A05)
    status: Mapped[PhotoStatus] = mapped_column(Enum(PhotoStatus, name="photo_status"), default=PhotoStatus.PROCESSING)
    # Plan Fase 2: se archiva (no se borra) si ya se usó en renders
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # DEC 06/11/2026: corrección manual (clases que el ADMIN apagó) y versión de las máscaras (llave de caché del Sprint 6)
    disabled_classes: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    masks_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DecorationCatalog(Base):  # SRS §4 DECORATION_CATALOG · catálogo de banquetes/servicios (SRS §6, DEC P-7)
    __tablename__ = "decoration_catalog"
    # SKU único entre los insumos vigentes; uno archivado libera su SKU
    __table_args__ = (
        Index("uq_catalog_tenant_sku_active", "tenant_id", "sku", unique=True, postgresql_where=text("archived_at IS NULL")),
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    category: Mapped[CatalogCategory] = mapped_column(Enum(CatalogCategory, name="catalog_category"))
    item_name: Mapped[str] = mapped_column(String(200))
    texture_sample_url: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    # DEC P-27 (Sprint 6): embedding SigLIP de la textura (pgvector) y su parche guardado en nuestro almacenamiento.
    # texture_source_url = la texture_sample_url que se procesó: si cambia, el parche y el embedding ya no valen.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    texture_patch_url: Mapped[str | None] = mapped_column(Text)
    texture_source_url: Mapped[str | None] = mapped_column(Text)
    texture_color: Mapped[str | None] = mapped_column(String(7))  # color del material (#rrggbb): prompt y verificación del render
    # DEC P-8
    sku: Mapped[str] = mapped_column(String(50))
    charge_unit: Mapped[ChargeUnit] = mapped_column(Enum(ChargeUnit, name="charge_unit"))
    available_in_quoter: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # DEC: borrar = archivar

    @classmethod
    def offered(cls):
        """Los conceptos que trae una plantilla nacen en $0 y ocultos: hasta tener precio, la empresa no los ofrece (DEC 23/12/2026)."""
        return or_(cls.unit_price > 0, cls.available_in_quoter.is_(True))


class Lead(Base):  # SRS §4 LEADS
    __tablename__ = "leads"
    __table_args__ = (Index("ix_leads_tenant_phone", "tenant_id", "phone"),)  # DEC: duplicados y bot de WhatsApp (Fase 3)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    first_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))  # E.164 (DEC); None si llegó por WhatsApp sin mostrar su teléfono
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
    __table_args__ = (UniqueConstraint("tenant_id", "quote_number", name="uq_quotations_tenant_number"),)
    id: Mapped[uuid.UUID] = pk()
    lead_id: Mapped[uuid.UUID] = fk("leads.id")
    quote_number: Mapped[str] = mapped_column(String(50))
    subtotal: Mapped[Decimal] = mapped_column(Money, default=0)  # suma de conceptos
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=0)  # el mayor entre volumen y cupón (P-13)
    total: Mapped[Decimal] = mapped_column(Money, default=0)
    status: Mapped[QuotationStatus] = mapped_column(Enum(QuotationStatus, name="quotation_status"), default=QuotationStatus.DRAFT)
    # DEC "Diseño del Sprint 3" · A06
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    event_date: Mapped[date | None] = mapped_column(Date)
    guest_count: Mapped[int | None] = mapped_column(Integer)
    location_id: Mapped[uuid.UUID | None] = fk("locations.id", nullable=True)
    coupon_id: Mapped[uuid.UUID | None] = fk("coupons.id", nullable=True)
    surcharge_amount: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")  # recargo por fecha festiva
    tax_amount: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")  # IVA (P-11)
    valid_until: Mapped[date | None] = mapped_column(Date)  # vigencia (Operativo §2.2)
    # DEC "Diseño del Sprint 4": al enviar se congela el desglose; las reglas nuevas ya no la cambian
    breakdown_json: Mapped[dict | None] = mapped_column(JSONB)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sprint 10b (riesgo L2 aceptado): quién aceptó. Sin usuario = en línea (B04, sin sesión); IP y navegador de esa petición
    accepted_by_user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    accepted_ip: Mapped[str | None] = mapped_column(String(64))
    accepted_user_agent: Mapped[str | None] = mapped_column(String(300))

    @property
    def acceptance(self) -> dict | None:
        if self.accepted_at is None:
            return None
        by = "USER" if self.accepted_by_user_id else "ONLINE"
        return {"by": by, "user_id": self.accepted_by_user_id, "ip": self.accepted_ip, "user_agent": self.accepted_user_agent}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RenderLevel(str, enum.Enum):  # DEC P-25 / P-23: campo extra sobre el contrato del SRS §5
    PREVIEW = "PREVIEW"  # SDXL-Lightning (Sprint 6)
    HIGH = "HIGH"  # SDXL completo + upscaling (Sprint 7)


class AIRenderCache(Base):  # SRS §4 AI_RENDER_CACHE
    __tablename__ = "ai_render_cache"
    __table_args__ = (Index("ix_render_cache_tenant_key", "tenant_id", "cache_key"),)
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID | None] = fk("quotations.id", nullable=True)  # DEC P-26: opcional hasta adjuntarlo
    selected_items_json: Mapped[dict] = mapped_column(JSONB)  # foto, insumos, luz, nivel y llave de caché
    rendered_image_url: Mapped[str | None] = mapped_column(Text)
    generation_time_ms: Mapped[int | None] = mapped_column(Integer)
    # Sprint 6 (DEC 06/11/2026): aislamiento, estado del trabajo, proveedor que lo hizo y avisos
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    location_photo_id: Mapped[uuid.UUID | None] = fk("location_photos.id", nullable=True)
    cache_key: Mapped[str] = mapped_column(String(64))
    level: Mapped[RenderLevel] = mapped_column(Enum(RenderLevel, name="render_level"), default=RenderLevel.PREVIEW)
    lighting_preset: Mapped[LightingPreset] = mapped_column(Enum(LightingPreset, name="lighting_preset"))
    status: Mapped[AiJobStatus] = mapped_column(Enum(AiJobStatus, name="ai_job_status", create_type=False), default=AiJobStatus.QUEUED)
    provider: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))
    warnings: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def fk_restrict(target: str) -> Mapped:
    """FK que impide borrar el padre (un recinto con eventos o apartados no se borra)."""
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="RESTRICT"), index=True)


class Event(Base):  # SRS §4 EVENTS
    __tablename__ = "events"
    __table_args__ = (
        # DEC: un recinto no puede tener dos eventos el mismo día (Operativo §2.1, §2.3); cancelar libera la fecha (P-42)
        Index("uq_events_location_date_active", "location_id", "event_date", unique=True, postgresql_where=text("status <> 'CANCELLED'")),
        Index("ix_events_retention", "status", "event_date", postgresql_where=text("guest_data_purged_at IS NULL")),
        Index("ix_events_survey_due", "survey_due_at", postgresql_where=text("status = 'CLOSED'")),
        CheckConstraint("(status = 'CANCELLED') = (cancelled_at IS NOT NULL)", name="ck_events_cancelled"),
        CheckConstraint("(status = 'CLOSED') = (closed_at IS NOT NULL AND closure_json IS NOT NULL AND survey_due_at IS NOT NULL)",
                        name="ck_events_closed"),
        CheckConstraint("guest_data_purged_at IS NULL OR status <> 'CONFIRMED'", name="ck_events_purged"),
    )
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    title: Mapped[str] = mapped_column(String(200))
    event_type: Mapped[EventType | None] = mapped_column(Enum(EventType, name="event_type"))
    event_date: Mapped[date] = mapped_column(Date)
    max_capacity: Mapped[int | None] = mapped_column(Integer)
    location_id: Mapped[uuid.UUID] = fk_restrict("locations.id")  # DEC
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC
    # Sprint 11b (SPRINT11B_DISENO §4.1)
    status: Mapped[EventStatus] = mapped_column(Enum(EventStatus, name="event_status"), default=EventStatus.CONFIRMED,
                                                server_default=EventStatus.CONFIRMED.value)
    # Cancelación (P-42): las cifras se congelan; el tope del REFUND nunca se recalcula
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancel_days_before: Mapped[int | None] = mapped_column(Integer)
    refund_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    paid_total_at_cancel: Mapped[Decimal | None] = mapped_column(Money)
    refund_amount: Mapped[Decimal | None] = mapped_column(Money)
    notify_guests: Mapped[bool | None] = mapped_column(Boolean)
    # Cierre (Operativo §2.6, Q13, Q14): closure_json es event_lifecycle.Closure
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closure_json: Mapped[dict | None] = mapped_column(JSONB)
    survey_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    guest_data_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # P-45 · Q16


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


class EventTable(Base):  # P-44 · mesas del evento; la geometría es de la Fase 4 (Operativo §2.4, B02)
    __tablename__ = "event_tables"
    __table_args__ = (UniqueConstraint("event_id", "number", name="uq_event_tables_event_number"),
                      UniqueConstraint("event_id", "id", name="uq_event_tables_event_id"),
                      CheckConstraint("num_nulls(shape, x_m, y_m, length_m, width_m, rotation_deg, seats) IN (0, 7)", name="ck_event_tables_geometry"),
                      CheckConstraint("seats BETWEEN 1 AND 40", name="ck_event_tables_seats"))
    id: Mapped[uuid.UUID] = pk()
    event_id: Mapped[uuid.UUID] = fk("events.id")
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str | None] = mapped_column(String(60))
    # Todo o nada: una mesa que llegó con la lista (B03) no tiene lugar en el plano hasta que alguien la coloca.
    # Metros desde la esquina superior izquierda del recinto (x a lo largo, y a lo ancho) al centro de la mesa.
    shape: Mapped[TableShape | None] = mapped_column(Enum(TableShape, name="table_shape"))
    x_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    y_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    length_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    width_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    rotation_deg: Mapped[int | None] = mapped_column(SmallInteger)
    seats: Mapped[int | None] = mapped_column(SmallInteger)


class EventLayout(Base):  # DEC "Tablas adicionales: TABLES/LAYOUTS" · Fase 4 · B02
    __tablename__ = "event_layouts"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # sube con cada guardado: nadie pisa el croquis de otro
    elements: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")  # lista de LayoutElement (schemas)
    last_save: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # {screen, seq, base}: reconoce un guardado repetido por la red
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class EventDetails(Base):  # P-44 · EVENT_DETAILS (dirección y mapa salen de locations)
    __tablename__ = "event_details"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    host_names: Mapped[str] = mapped_column(String(200))
    reception_time: Mapped[time | None] = mapped_column(Time)
    dress_code: Mapped[str | None] = mapped_column(Text)
    parking: Mapped[str | None] = mapped_column(Text)
    menu_options: Mapped[list] = mapped_column(JSONB, server_default="[]")  # lista de MenuOption (schemas)
    rsvp_deadline: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Guest(Base):  # SRS §4 GUESTS
    __tablename__ = "guests"
    __table_args__ = (
        CheckConstraint("party_size BETWEEN 1 AND 20", name="ck_guests_party_size"),  # Q5 · tope Q18
        CheckConstraint("jsonb_typeof(menu_counts) = 'object'", name="ck_guests_menu_counts_object"),
        Index("ix_guests_wa_contact_id", "wa_contact_id", postgresql_where=text("wa_contact_id IS NOT NULL")),
        Index("uq_guests_event_phone", "event_id", "phone", unique=True, postgresql_where=text("phone IS NOT NULL")),
        # 0025: ON DELETE SET NULL (table_id); la base no deja una mesa de otro evento
        ForeignKeyConstraint(["event_id", "table_id"], ["event_tables.event_id", "event_tables.id"], name="fk_guests_event_table"),
    )
    id: Mapped[uuid.UUID] = pk()
    event_id: Mapped[uuid.UUID] = fk("events.id")
    first_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))  # E.164
    rsvp_status: Mapped[RsvpStatus] = mapped_column(Enum(RsvpStatus, name="rsvp_status"), default=RsvpStatus.PENDING,
                                                    server_default=RsvpStatus.PENDING.value)  # P-47
    selected_menu: Mapped[str | None] = mapped_column(String(100))  # Q5: el platillo del grupo (toque 2)
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # P-44 · Op §2.4
    allergies: Mapped[str | None] = mapped_column(Text)
    needs_high_chair: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    group_name: Mapped[str | None] = mapped_column(String(120))
    # Q5: personas que cubre la fila y su reparto {código: personas}; solo los escriben guest_flow y el PATCH de B03
    party_size: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    menu_counts: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    # Q3: el último toque después de la fecha límite
    late_rsvp_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    late_rsvp_tap: Mapped[LateTap | None] = mapped_column(Enum(LateTap, name="late_tap"))
    # P-38: su número ya es de otra persona y todavía no muestra el nuevo; sigue en esta conversación (wa_contacts, sin FK)
    wa_contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @hybrid_property
    def has_whatsapp(self) -> bool:
        return (self.phone is not None) | (self.wa_contact_id is not None)

    @has_whatsapp.inplace.expression
    @classmethod
    def _has_whatsapp(cls):
        return cls.phone.is_not(None) | cls.wa_contact_id.is_not(None)

    @property
    def address(self) -> dict:
        """A dónde le escribe el broker y, si es a un teléfono, desde cuándo se conoce (whatsapp_portal.dial)."""
        return {"phone": self.phone, "phone_since": self.created_at.isoformat()} if self.phone else {"contact_id": str(self.wa_contact_id)}

    @classmethod
    def writes(cls, sender: dict):
        """Las filas de quien escribe: `sender` es {phone} o {contact_id}."""
        if sender.get("phone"):
            return cls.phone == sender["phone"]
        return cls.wa_contact_id == uuid.UUID(str(sender["contact_id"])) if sender.get("contact_id") else false()


class Invitation(Base):  # SRS §4 INVITATIONS
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = pk()
    guest_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guests.id", ondelete="CASCADE"), unique=True, index=True)  # R2
    qr_code_hash: Mapped[str | None] = mapped_column(String(128), unique=True)  # P-41: NULL hasta que confirma
    whatsapp_msg_id: Mapped[str | None] = mapped_column(String(200))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pass_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Q25: el pase vigente ya salió


class CheckIn(Base):  # Fase 4 · Operativo §2.5 · un renglón por cada vez que entran personas de una fila (Q5: N por pase)
    __tablename__ = "check_ins"
    __table_args__ = (CheckConstraint("people BETWEEN 1 AND 20", name="ck_check_ins_people"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)  # lo genera el teléfono: reenviar la cola no duplica
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID] = fk("guests.id")
    people: Mapped[int] = mapped_column(SmallInteger)
    method: Mapped[CheckInMethod] = mapped_column(Enum(CheckInMethod, name="check_in_method"))
    gate: Mapped[str] = mapped_column(String(60))
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # hora del teléfono, que pudo estar sin red
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OutgoingMixin:
    """Un mensaje que manda el tick del broker (app/outgoing.py)."""
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # al autorizar, como las invitaciones (R3b)
    skipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Q37: no cupo en el plan; no se reintenta
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # fallas del proveedor
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CancelNotice(OutgoingMixin, Base):  # P-42: el aviso de cancelación a cada invitado con invitación enviada
    __tablename__ = "cancel_notices"
    __table_args__ = (Index("ix_cancel_notices_pending", "tenant_id", postgresql_where=text("sent_at IS NULL AND skipped_at IS NULL")),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("guests.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SurveyResponse(OutgoingMixin, Base):  # P-46 · Operativo §2.6 · C05: una fila por destinatario
    __tablename__ = "survey_responses"
    __table_args__ = (
        CheckConstraint("salon BETWEEN 1 AND 5", name="ck_survey_salon"),
        CheckConstraint("banquet BETWEEN 1 AND 5", name="ck_survey_banquet"),
        CheckConstraint("service BETWEEN 1 AND 5", name="ck_survey_service"),
        CheckConstraint("length(comment) <= 1000", name="ck_survey_comment"),
        Index("uq_survey_event_guest", "event_id", "guest_id", unique=True, postgresql_where=text("guest_id IS NOT NULL")),
        Index("uq_survey_event_host", "event_id", unique=True, postgresql_where=text("guest_id IS NULL")),
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("guests.id", ondelete="CASCADE"), index=True)  # NULL = el anfitrión
    salon: Mapped[int | None] = mapped_column(SmallInteger)
    banquet: Mapped[int | None] = mapped_column(SmallInteger)
    service: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # la tercera calificación
    comment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


Percent = Numeric(5, 2)


class BusinessRules(Base):  # SRS §4 BUSINESS_RULES · una fila por tenant
    __tablename__ = "business_rules"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_business_rules_tenant"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    deposit_percentage: Mapped[Decimal] = mapped_column(Percent)  # SRS §4 · anticipo (Operativo §2.3, §3.1)
    cancellation_policy_json: Mapped[dict | None] = mapped_column(JSONB)  # SRS §4 · tramos de reembolso (Operativo §3.1)
    # DEC P-9 / "Diseño del Sprint 3"
    second_payment_percentage: Mapped[Decimal] = mapped_column(Percent, server_default="40")
    second_payment_days_before: Mapped[int] = mapped_column(Integer, server_default="90")
    final_payment_percentage: Mapped[Decimal] = mapped_column(Percent, server_default="30")
    final_payment_days_before: Mapped[int] = mapped_column(Integer, server_default="15")
    tentative_hold_hours: Mapped[int] = mapped_column(Integer, server_default="48")  # DEC apartado tentativo
    quote_validity_days: Mapped[int] = mapped_column(Integer, server_default="7")  # Operativo §2.2 "ej. 7 días"
    guest_tolerance_percentage: Mapped[Decimal] = mapped_column(Percent, server_default="5")  # Operativo §3.1
    extra_guest_price: Mapped[Decimal] = mapped_column(Money, server_default="0")  # Operativo §3.1
    volume_discount_tiers: Mapped[list] = mapped_column(JSONB, server_default="[]")  # Operativo §2.2
    volume_discount_categories: Mapped[list] = mapped_column(JSONB, server_default='["BANQUETE", "BEBIDAS"]')  # P-21
    holiday_surcharge_percentage: Mapped[Decimal] = mapped_column(Percent, server_default="0")  # Operativo §2.2
    # DEC 05/11/2026: los festivos de ley se calculan por año (app.pricing); aquí solo lo propio del salón
    custom_holidays: Mapped[list] = mapped_column(JSONB, server_default="[]")  # "MM-DD" cada año o "AAAA-MM-DD" una vez
    excluded_legal_holidays: Mapped[list] = mapped_column(JSONB, server_default="[]")  # claves de pricing.LEGAL_HOLIDAYS
    tax_percentage: Mapped[Decimal] = mapped_column(Percent, server_default="16")  # P-11
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Coupon(Base):  # DEC P-9 "tabla COUPONS" · Operativo §2.2 "código de cupón promocional" · A07
    __tablename__ = "coupons"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_coupons_tenant_code"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    code: Mapped[str] = mapped_column(String(40))  # en mayúsculas
    discount_percentage: Mapped[Decimal] = mapped_column(Percent)
    valid_until: Mapped[date | None] = mapped_column(Date)
    max_uses: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Appointment(Base):  # DEC "Tablas adicionales: APPOINTMENTS" · Operativo §2.1 · A03
    __tablename__ = "appointments"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    lead_id: Mapped[uuid.UUID] = fk("leads.id")
    location_id: Mapped[uuid.UUID | None] = fk("locations.id", nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[AppointmentStatus] = mapped_column(Enum(AppointmentStatus, name="appointment_status"), default=AppointmentStatus.SCHEDULED, server_default=AppointmentStatus.SCHEDULED.value)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeadActivity(Base):  # DEC "LEAD_ACTIVITIES" · A03 bitácora · Operativo §2.6
    __tablename__ = "lead_activities"
    id: Mapped[uuid.UUID] = pk()
    lead_id: Mapped[uuid.UUID] = fk("leads.id")
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(30))  # CREATED, UPDATED, STAGE_CHANGED, APPOINTMENT, ARCHIVED
    description: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class Payment(Base):  # DEC "Tablas adicionales: PAYMENTS" · P-16 (lo registra el ejecutivo) · Operativo §2.3, §3.1
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    quotation_id: Mapped[uuid.UUID] = fk_restrict("quotations.id")
    kind: Mapped[PaymentKind] = mapped_column(Enum(PaymentKind, name="payment_kind"))
    amount: Mapped[Decimal] = mapped_column(Money)
    paid_at: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    registered_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuotationItem(Base):  # DEC "Tablas adicionales: QUOTATION_ITEMS" · Operativo §2.2
    """Concepto de la cotización con copia del insumo al momento de cotizar."""
    __tablename__ = "quotation_items"
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    catalog_item_id: Mapped[uuid.UUID] = fk_restrict("decoration_catalog.id")
    item_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[CatalogCategory] = mapped_column(Enum(CatalogCategory, name="catalog_category"))
    charge_unit: Mapped[ChargeUnit] = mapped_column(Enum(ChargeUnit, name="charge_unit"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def line_total(self) -> Decimal:
        from app.pricing import money

        return money(self.quantity * self.unit_price)


class UsageEvent(Base):  # DEC 06/11/2026: registro de consumo por tenant (renders, mensajes de WhatsApp)
    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_tenant_kind_created", "tenant_id", "kind", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    kind: Mapped[UsageKind] = mapped_column(Enum(UsageKind, name="usage_kind"))
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Procesamiento IA (DEC 06/11/2026, P-22) ----------
class AiSettings(Base):
    """Configuración global del procesamiento IA (una sola fila). En base de datos para cambiarla en caliente."""
    __tablename__ = "ai_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    active_provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False), default=AiProvider.LOCAL)
    fallback_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # P-40 (Sprint 10): modelo de lenguaje del bot, elegido en "Procesamiento IA". NUBE = solo la interfaz (OpenAI compatible)
    llm_provider: Mapped[str] = mapped_column(String(10), server_default="LOCAL")  # LOCAL | CLOUD
    llm_cloud_url: Mapped[str | None] = mapped_column(String(300))
    llm_cloud_model: Mapped[str | None] = mapped_column(String(100))
    llm_credentials_encrypted: Mapped[str | None] = mapped_column(Text)  # Fernet: {"api_key"}
    llm_credentials_hint: Mapped[str | None] = mapped_column(String(100))
    llm_last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    llm_last_test_detail: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AiProviderConfig(Base):
    """Credenciales (cifradas en reposo) y última prueba de conexión de cada proveedor."""
    __tablename__ = "ai_provider_configs"
    provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False), primary_key=True)
    credentials_encrypted: Mapped[str | None] = mapped_column(Text)
    credentials_hint: Mapped[str | None] = mapped_column(String(100))  # enmascarado: lo único que sale por la API
    credentials_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tested_version: Mapped[int | None] = mapped_column(Integer)  # versión de credenciales con la que pasó la prueba
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_detail: Mapped[dict | None] = mapped_column(JSONB)


class AiProviderChange(Base):
    """Historial de cambios del panel: quién, cuándo, de qué a qué (sin secretos)."""
    __tablename__ = "ai_provider_changes"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    scope: Mapped[str] = mapped_column(String(80))  # GLOBAL, FALLBACK, CREDENTIALS:<prov>, TENANT:<id>
    from_value: Mapped[str | None] = mapped_column(String(200))
    to_value: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AiJob(Base):
    """Trabajo de IA con el proveedor que lo ejecutó y sus tiempos reales (DEC: métricas y meta < 4 s)."""
    __tablename__ = "ai_jobs"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID | None] = fk("tenants.id", nullable=True)  # None: pruebas del panel
    kind: Mapped[AiJobKind] = mapped_column(Enum(AiJobKind, name="ai_job_kind"))
    status: Mapped[AiJobStatus] = mapped_column(Enum(AiJobStatus, name="ai_job_status"), default=AiJobStatus.QUEUED)
    provider: Mapped[AiProvider] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))  # con el que empezó
    provider_used: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))  # tras un respaldo
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    payload: Mapped[dict | None] = mapped_column(JSONB)  # lo que se pidió; la fuente de verdad frente al callback
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------- Fase 3 · WhatsApp (P-38, P-39, P-40, P-46; aprobadas 14/11/2026) ----------
# Esquema propio `whatsapp`: lo escribe whatsapp-broker (conversación); el core-api configura canales y lee mensajes.
# Valores cerrados como texto (no tipos ENUM de PostgreSQL) para que el broker los use sin compartir este módulo.
WA = {"schema": "whatsapp"}
KNOWLEDGE_DIM = 1024  # bge-m3 (P-40)


class WaChannel(Base):  # P-39: un número de WhatsApp de un tenant (SIMULADOR o META_CLOUD)
    __tablename__ = "wa_channels"
    __table_args__ = (UniqueConstraint("phone_number_id", name="uq_wa_channels_phone_number_id"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    provider: Mapped[str] = mapped_column(String(20))  # SIMULATOR | META_CLOUD
    phone_number_id: Mapped[str] = mapped_column(String(64))
    waba_id: Mapped[str | None] = mapped_column(String(64))
    credentials_encrypted: Mapped[str | None] = mapped_column(Text)  # Fernet: access_token, app_secret, verify_token
    credentials_hint: Mapped[str | None] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_detail: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WaContact(Base):  # quien escribe por un canal; ventana de 24 h
    __tablename__ = "wa_contacts"
    __table_args__ = (UniqueConstraint("channel_id", "phone", name="uq_wa_contacts_channel_phone"),
                      UniqueConstraint("channel_id", "wa_user_id", name="uq_wa_contacts_channel_user"),
                      CheckConstraint("phone IS NOT NULL OR wa_user_id IS NOT NULL", name="ck_wa_contacts_identity"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    phone: Mapped[str | None] = mapped_column(String(40))  # E.164
    wa_user_id: Mapped[str | None] = mapped_column(String(150))  # BSUID de Meta: quien tiene nombre de usuario puede llegar sin teléfono
    name: Mapped[str | None] = mapped_column(String(200))
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(10), server_default="BOT")  # BOT | HUMAN (guardarrail 5)
    lead_id: Mapped[uuid.UUID | None] = fk("leads.id", nullable=True)  # Sprint 10: el lead de esta conversación
    state: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # estado del diálogo comercial (oferta pendiente, etc.)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WaMessage(Base):  # entradas (idempotentes por message_id de Meta) y salidas
    __tablename__ = "wa_messages"
    __table_args__ = (
        Index("uq_wa_messages_provider_id", "channel_id", "provider_message_id", unique=True,
              postgresql_where=text("provider_message_id IS NOT NULL")),
        WA,
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    contact_id: Mapped[uuid.UUID] = fk("whatsapp.wa_contacts.id")
    direction: Mapped[str] = mapped_column(String(3))  # IN | OUT
    provider_message_id: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # text | interactive | template | image | document
    sender: Mapped[str] = mapped_column(String(7))  # CONTACT | BOT | AGENT (quién lo escribió; MrM 20/11/2026)
    agent_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # solo si AGENT
    body: Mapped[dict] = mapped_column(JSONB)
    # IN: QUEUED → DONE | DEAD (cola de fallidos) · OUT: SENT → DELIVERED → READ | FAILED
    status: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class WaTemplate(Base):  # plantillas aprobadas (fuera de la ventana de 24 h)
    __tablename__ = "wa_templates"
    __table_args__ = (UniqueConstraint("channel_id", "name", "language", name="uq_wa_templates_channel_name_lang"), WA)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    channel_id: Mapped[uuid.UUID] = fk("whatsapp.wa_channels.id")
    name: Mapped[str] = mapped_column(String(100))
    language: Mapped[str] = mapped_column(String(10), server_default="es_MX")
    category: Mapped[str] = mapped_column(String(20))  # UTILITY | MARKETING | AUTHENTICATION
    status: Mapped[str] = mapped_column(String(12))  # APPROVED | PENDING | REJECTED
    components: Mapped[list] = mapped_column(JSONB, server_default="[]")


class BotTurn(Base):  # guardarrail 4: cada respuesta del bot queda registrada
    __tablename__ = "bot_turns"
    __table_args__ = (WA,)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    message_id: Mapped[uuid.UUID] = fk("whatsapp.wa_messages.id")
    model: Mapped[str] = mapped_column(String(100))
    device: Mapped[str] = mapped_column(String(10))  # GPU | CPU | CLOUD
    retrieved: Mapped[list] = mapped_column(JSONB, server_default="[]")
    answer: Mapped[str] = mapped_column(Text)
    handoff: Mapped[bool] = mapped_column(Boolean, server_default="false")
    latency_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeChunk(Base):  # P-40 RAG: fragmentos del tenant con embedding bge-m3
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "content_hash", name="uq_knowledge_chunks_tenant_hash"),
        Index("ix_knowledge_chunks_embedding", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        WA,
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    source_type: Mapped[str] = mapped_column(String(20))  # CATALOGO | REGLAS | RECINTO | EVENTO | FAQ
    source_id: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(KNOWLEDGE_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HostInvite(Base):  # P-43: enlace de un solo uso para que el anfitrión defina su contraseña
    __tablename__ = "host_invites"
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
    lead_id: Mapped[uuid.UUID | None] = fk("leads.id", nullable=True)  # "Reenviar acceso" encuentra al HOST por su lead
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256: el token en claro solo viaja por WhatsApp
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
