"""SRS §4 · prospectos, cotizaciones, reglas de negocio y pagos."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Enum, func, Index, Integer, Numeric, SmallInteger, String, Text, text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, fk, fk_restrict, Money, Percent, pk
from app.models.enums import (AppointmentStatus, CatalogCategory, ChargeUnit, EventType, HoldStatus, LeadSource, LeadStage, PaymentKind,
                              QuotationStatus)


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


class BusinessRules(Base):  # SRS §4 BUSINESS_RULES · una fila por tenant
    __tablename__ = "business_rules"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_business_rules_tenant"), CheckConstraint("max_party_size BETWEEN 1 AND 20", name="ck_business_rules_max_party_size"))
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
    # MrM 24/12/2026: lo decide el administrador del salón (Q18 y Q23)
    max_party_size: Mapped[int] = mapped_column(SmallInteger, server_default="20")
    warn_over_capacity: Mapped[bool] = mapped_column(Boolean, server_default="true")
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
