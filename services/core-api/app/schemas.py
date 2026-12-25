import uuid
from datetime import date, datetime, time
from decimal import Decimal

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.models import (
    RenderLevel,
    AppointmentStatus, CatalogCategory, ChargeUnit, CheckInMethod, EventStatus, EventType, LeadSource, LeadStage, LightingPreset, PaymentKind, QuotationStatus,
    TableShape, UserRole,
)
from app.phones import to_e164
from app.security import check_password_length

# DEC: teléfono del lead en E.164 (+52 por defecto) al crear y al editar
Phone = Annotated[str, Field(min_length=7, max_length=40), AfterValidator(to_e164)]


def _no_nul(text: str) -> str:
    if "\x00" in text:  # PostgreSQL no lo guarda
        raise ValueError("El texto trae un carácter no válido")
    return text


PlainText = Annotated[str, AfterValidator(_no_nul)]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    """DEC 12/11/2026: la web usa la cookie; el token en el cuerpo es para clientes sin navegador (app móvil).
    Si el usuario tiene verificación en dos pasos, `mfa_required` y `mfa_token` (5 min) en lugar de la sesión."""
    access_token: str | None = None
    token_type: str = "bearer"
    mfa_required: bool = False
    mfa_token: str | None = None


class TotpLoginIn(BaseModel):
    mfa_token: str = Field(max_length=2000)
    code: PlainText = Field(min_length=6, max_length=16)


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class TotpSetupIn(BaseModel):
    """Si la verificación ya está activa, cambiarla pide un código vigente (o de respaldo)."""
    current_code: str | None = Field(default=None, min_length=6, max_length=16)


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class TotpEnabledOut(TokenOut):
    backup_codes: list[str]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tenant_id: uuid.UUID | None  # None solo para PLATFORM_OWNER
    email: str
    full_name: str
    role: UserRole


WorkerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), AfterValidator(_no_nul)]
WorkerPassword = Annotated[str, Field(min_length=8, max_length=200), AfterValidator(check_password_length)]


class WorkerIn(BaseModel):
    full_name: WorkerName
    email: EmailStr = Field(max_length=320)
    password: WorkerPassword


class WorkerPatch(BaseModel):
    full_name: WorkerName | None = None
    email: EmailStr | None = Field(default=None, max_length=320)
    password: WorkerPassword | None = None


class BrandOut(BaseModel):
    """Marca de la empresa (DEC 23/12/2026): el portal, B04 y el acceso del anfitrión se pintan con ella."""
    model_config = ConfigDict(from_attributes=True)
    name: str
    tagline: str | None
    palette: dict[str, str]  # primary, soft, ink, dark
    logo_url: str | None
    contact_phone: str | None
    contact_email: str | None
    website: str | None
    proposal_note: str | None


class EventTypeOut(BaseModel):
    code: EventType
    label: str
    active: bool


class TenantPlanOut(BaseModel):
    """Plan del tenant que ve el portal (DEC módulos contratables)."""
    id: uuid.UUID
    name: str
    timezone: str
    modules: list[str]  # efectivos: contratados y no apagados en este entorno
    contracted_modules: list[str]
    limits: dict[str, int | None]
    brand: BrandOut
    event_types: list[EventTypeOut]
    stage_labels: dict[str, str]


class MeOut(UserOut):
    tenant: TenantPlanOut | None = None
    totp_enabled: bool = False  # DEC 12/11/2026: solo cuenta para el PLATFORM_OWNER


class AmbiancePreferences(BaseModel):
    """DEC P-19: misma forma que el contrato de SRS §5 /ai/render-decoration (foto y luz opcionales en el lead)."""
    model_config = ConfigDict(extra="forbid")
    location_photo_id: uuid.UUID | None = None
    selected_decoration_ids: list[PlainText]
    lighting_preset: LightingPreset | None = None


# SRS §4 LEADS (first_name, phone, stage, budget) + DEC P-1 / P-19
INT4_MAX = 2_147_483_647  # límite de la columna INTEGER de PostgreSQL


class LeadFields(BaseModel):
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)  # NUMERIC(12,2)
    last_name: PlainText | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    event_type: EventType | None = None
    tentative_date: date | None = None
    guest_count: int | None = Field(default=None, ge=0, le=INT4_MAX)
    preferred_location_id: uuid.UUID | None = None
    source: LeadSource | None = None
    assigned_user_id: uuid.UUID | None = None
    score: int | None = Field(default=None, ge=0, le=100)
    next_action: PlainText | None = None
    ambiance_preferences: AmbiancePreferences | None = None


def _not_too_old(day: date) -> date:
    if day.year < 2000:  # con años remotos las fechas de pago se salen del calendario
        raise ValueError("La fecha tentativa debe ser del año 2000 en adelante")
    return day


class LeadInput(LeadFields):
    """Lo que se recibe: el mínimo de la fecha no aplica a LeadOut, para no dejar de leer filas ya guardadas."""
    tentative_date: Annotated[date, AfterValidator(_not_too_old)] | None = None


class LeadCreate(LeadInput):
    first_name: PlainText = Field(min_length=1, max_length=200)
    phone: Phone


class LeadUpdate(LeadInput):
    """Sin `stage`: la etapa solo cambia por PATCH /stage (DEC P-6)."""
    first_name: PlainText | None = Field(default=None, min_length=1, max_length=200)
    phone: Phone | None = None


class StageUpdate(BaseModel):
    stage: LeadStage


class LeadEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: EventStatus


class LeadOut(LeadFields):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    first_name: str
    phone: str | None
    stage: LeadStage
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    next_appointment: "AppointmentOut | None" = None
    event: LeadEvent | None = None  # el vigente o, si no hay, el más reciente (A03, Operativo §2.6)
    deposit_quotation_id: uuid.UUID | None = None  # aceptada y todavía sin evento: espera anticipo (P-16)
    waiting_advisor: bool = False  # espera a una persona del salón (#115)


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
    # SRS §5: contrato exacto
    location_photo_id: uuid.UUID
    selected_decoration_ids: list[PlainText]
    lighting_preset: LightingPreset
    # campos extra aprobados (DEC P-25, P-26): opcionales, el contrato del SRS sigue funcionando tal cual
    level: RenderLevel = RenderLevel.PREVIEW
    quotation_id: uuid.UUID | None = None


# ---------- Sprint 2 ----------
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]  # NUMERIC(12,2)
Url = Annotated[str, Field(max_length=2000, pattern=r"^https?://[^\x00]*$")]


class CatalogItemUpdate(BaseModel):
    """SRS §4 DECORATION_CATALOG (category, item_name, texture_sample_url, unit_price) + DEC P-8."""
    category: CatalogCategory | None = None
    item_name: PlainText | None = Field(default=None, min_length=1, max_length=200)
    texture_sample_url: Url | None = None
    unit_price: Money | None = None
    sku: PlainText | None = Field(default=None, min_length=1, max_length=50)
    charge_unit: ChargeUnit | None = None
    available_in_quoter: bool | None = None


class CatalogItemIn(CatalogItemUpdate):
    category: CatalogCategory
    item_name: PlainText = Field(min_length=1, max_length=200)
    unit_price: Money
    sku: PlainText = Field(min_length=1, max_length=50)
    charge_unit: ChargeUnit
    available_in_quoter: bool = True


class CatalogItemOut(CatalogItemIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    archived_at: datetime | None


class LocationUpdate(BaseModel):
    """SRS §4 LOCATIONS (name, address, geo_coordinates PostGIS) · lat/lng se guardan como POINT 4326."""
    name: PlainText | None = Field(default=None, min_length=1, max_length=200)
    address: PlainText | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    # DEC: aforos (Operativo §1.1, §3.1) y medidas métricas (Operativo §2.4)
    banquet_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)
    cocktail_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)
    area_m2: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    length_m: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    width_m: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)


class LocationIn(LocationUpdate):
    name: PlainText = Field(min_length=1, max_length=200)


class LocationOut(LocationIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class AppointmentUpdate(BaseModel):
    title: PlainText | None = Field(default=None, min_length=1, max_length=200)
    scheduled_at: datetime | None = None
    status: AppointmentStatus | None = None
    location_id: uuid.UUID | None = None
    notes: PlainText | None = None


class AppointmentIn(AppointmentUpdate):
    title: PlainText = Field(min_length=1, max_length=200)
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



# ---------- Sprint 3 · motor de reglas (SRS §4 BUSINESS_RULES + DEC P-9) ----------
Pct = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Days = Annotated[int, Field(ge=0, le=3650)]


class CancellationTier(BaseModel):
    min_days_before: Days
    refund_percentage: Pct


class VolumeTier(BaseModel):
    min_guests: int = Field(ge=1, le=INT4_MAX)
    discount_percentage: Pct


def _custom_holiday(value: str) -> str:
    """DEC: "MM-DD" (cada año) o "AAAA-MM-DD" (una sola vez), con fecha real."""
    try:
        date.fromisoformat(value if len(value) == 10 else f"2000-{value}")  # 2000 es bisiesto: acepta 02-29
    except ValueError:
        raise ValueError(f"Fecha festiva no válida: {value} (usa MM-DD o AAAA-MM-DD)")
    return value


CustomHoliday = Annotated[str, Field(pattern=r"^(\d{4}-)?\d{2}-\d{2}$"), AfterValidator(_custom_holiday)]
LegalHolidayKey = Literal[
    "ANIO_NUEVO", "CONSTITUCION", "BENITO_JUAREZ", "TRABAJO", "INDEPENDENCIA", "TRANSMISION_PODER", "REVOLUCION", "NAVIDAD", "FIN_DE_ANIO",
]


class HolidayOut(BaseModel):
    """Festivo de un año concreto, para A07."""
    date: date
    name: str
    source: Literal["LEY", "SALON"]
    key: str | None = None  # clave del festivo de ley (para excluirlo) o el valor guardado del salón
    excluded: bool = False


class BusinessRulesIn(BaseModel):
    """Operativo §3.1 "parametrizar sin programar" · A07."""
    deposit_percentage: Pct
    second_payment_percentage: Pct
    second_payment_days_before: Days
    final_payment_percentage: Pct
    final_payment_days_before: Days
    tentative_hold_hours: int = Field(ge=1, le=720)
    quote_validity_days: int = Field(ge=1, le=365)
    guest_tolerance_percentage: Pct
    extra_guest_price: Money
    volume_discount_tiers: list[VolumeTier] = Field(max_length=20)
    volume_discount_categories: list[CatalogCategory] = Field(max_length=12)
    holiday_surcharge_percentage: Pct
    custom_holidays: list[CustomHoliday] = Field(max_length=200)
    excluded_legal_holidays: list[LegalHolidayKey] = Field(max_length=9)
    tax_percentage: Pct
    cancellation_policy_json: list[CancellationTier] = Field(min_length=1, max_length=20)
    max_party_size: int = Field(default=20, ge=1, le=20)
    warn_over_capacity: bool = True

    @model_validator(mode="after")
    def _consistent(self):
        total = self.deposit_percentage + self.second_payment_percentage + self.final_payment_percentage
        if total != 100:
            raise ValueError(f"Anticipo + 2.º pago + liquidación deben sumar 100% (suman {total}%)")
        if self.second_payment_days_before <= self.final_payment_days_before:
            raise ValueError("El 2.º pago debe vencer antes que la liquidación (más días antes del evento)")
        if not any(t.min_days_before == 0 for t in self.cancellation_policy_json):
            raise ValueError("La política de cancelación necesita un tramo desde 0 días")
        if len({t.min_days_before for t in self.cancellation_policy_json}) != len(self.cancellation_policy_json):
            raise ValueError("Hay tramos de cancelación repetidos")
        if len({t.min_guests for t in self.volume_discount_tiers}) != len(self.volume_discount_tiers):
            raise ValueError("Hay tramos de descuento por volumen repetidos")
        return self


class BusinessRulesOut(BusinessRulesIn):
    model_config = ConfigDict(from_attributes=True)
    updated_at: datetime


class CouponUpdate(BaseModel):
    discount_percentage: Pct | None = None
    valid_until: date | None = None
    max_uses: int | None = Field(default=None, ge=1, le=INT4_MAX)
    active: bool | None = None


class CouponIn(CouponUpdate):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    discount_percentage: Pct
    active: bool = True


class CouponOut(CouponIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    uses: int = 0


# ---------- Sprint 3 · cotizaciones (SRS §4 QUOTATIONS + DEC QUOTATION_ITEMS) ----------
class QuotationCreate(BaseModel):
    lead_id: uuid.UUID


class QuotationUpdate(BaseModel):
    event_date: date | None = None
    guest_count: int | None = Field(default=None, ge=0, le=INT4_MAX)
    location_id: uuid.UUID | None = None
    coupon_code: PlainText | None = Field(default=None, max_length=40)  # null o "" lo quita


class QuotationItemIn(BaseModel):
    catalog_item_id: uuid.UUID
    quantity: Decimal = Field(ge=Decimal("0.01"), max_digits=10, decimal_places=2)


class QuotationItemUpdate(BaseModel):
    quantity: Decimal = Field(ge=Decimal("0.01"), max_digits=10, decimal_places=2)


class QuotationItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    catalog_item_id: uuid.UUID
    item_name: str
    category: CatalogCategory
    charge_unit: ChargeUnit
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class Acceptance(BaseModel):
    by: Literal["ONLINE", "USER"]
    user_id: uuid.UUID | None
    ip: str | None
    user_agent: str | None


class QuotationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    lead_id: uuid.UUID
    quote_number: str
    status: QuotationStatus
    subtotal: Decimal
    discount_amount: Decimal
    total: Decimal
    event_date: date | None
    guest_count: int | None
    location_id: uuid.UUID | None
    valid_until: date | None
    updated_at: datetime
    acceptance: "Acceptance | None" = None  # Sprint 10b: quién aceptó, IP y navegador (A03)
    date_held_by_other: bool = False  # la fecha y el recinto ya los tiene otro lead (apartado o evento): A03 lo avisa


class PaymentIn(BaseModel):
    """DEC PAYMENTS · P-16: el ejecutivo registra el pago."""
    kind: PaymentKind
    amount: Decimal = Field(ge=Decimal("0.01"), max_digits=12, decimal_places=2)
    paid_at: date | None = None  # hoy si no se indica
    notes: PlainText | None = Field(default=None, max_length=500)


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: PaymentKind
    amount: Decimal
    paid_at: date
    notes: str | None


class QuotationOut(QuotationSummary):
    date_confirmed_elsewhere: bool = False  # el evento de esa fecha es de otra cotización del mismo lead
    """Cotización completa con su desglose (A06)."""
    coupon_code: str | None
    surcharge_amount: Decimal
    tax_amount: Decimal
    items: list[QuotationItemOut]
    breakdown: dict  # salida de app.pricing.calculate (congelada al enviar)
    # Sprint 4
    sent_at: datetime | None = None
    accepted_at: datetime | None = None
    payments: list[PaymentOut] = []
    paid_total: Decimal = Decimal("0.00")  # sin REFUND
    event_id: uuid.UUID | None = None
    # Sprint 11b (P-42): con el evento cancelado, lo reembolsado y su tope
    event_status: EventStatus | None = None
    refunded_total: Decimal = Decimal("0.00")
    refund_amount: Decimal | None = None
    hold_expires_at: datetime | None = None  # apartado vigente de este lead


# ---------- Sprint 11 · invitados (SPRINT11_DISENO §3, P-44) ----------
NO_NUL = r"^[^\x00]*$"  # PostgreSQL no guarda \u0000


class MenuOption(BaseModel):  # P-44 · Op §2.4 / §3.3
    code: str = Field(pattern=r"^[A-Z0-9_]{1,20}$")  # lo que se guarda en GUESTS.selected_menu y en menu_counts
    name: str = Field(min_length=1, max_length=60, pattern=NO_NUL)
    button: str = Field(min_length=1, max_length=20, pattern=NO_NUL)  # título del botón de WhatsApp (límite de Meta, Q4)
    description: str | None = Field(default=None, max_length=72, pattern=NO_NUL)


class EventDetailsIn(BaseModel):  # P-44 · EVENT_DETAILS
    host_names: str = Field(min_length=1, max_length=200, pattern=NO_NUL)
    reception_time: time | None = None
    dress_code: str | None = Field(default=None, max_length=500, pattern=NO_NUL)
    parking: str | None = Field(default=None, max_length=500, pattern=NO_NUL)
    menu_options: list[MenuOption] = Field(min_length=1, max_length=10)
    rsvp_deadline: date | None = None
    # como GuestPatch.seen: lo que se veía al abrir el formulario
    seen: dict[Literal["host_names", "reception_time", "dress_code", "parking", "menu_options", "rsvp_deadline"], Any] | None = None

    @model_validator(mode="after")
    def unique_codes(self):
        if len({m.code for m in self.menu_options}) != len(self.menu_options):
            raise ValueError("Cada platillo necesita un código distinto")
        return self


# lo que se veía al abrir la ficha: si el invitado o el croquis ya lo cambiaron, 409 en vez de borrarlo
SeenGuest = dict[Literal["group_name", "table_number", "allergies", "needs_high_chair", "party_size", "menu_counts", "rsvp_status"], Any]


class GuestPatch(BaseModel):  # B03 · §6.1 (no cambia rsvp_status: eso solo lo hace el invitado)
    group_name: str | None = Field(default=None, max_length=120, pattern=NO_NUL)
    table_number: int | None = Field(default=None, ge=1, le=9999)
    allergies: str | None = Field(default=None, max_length=1000, pattern=NO_NUL)
    needs_high_chair: bool | None = None
    party_size: int | None = Field(default=None, ge=1, le=20)
    menu_counts: dict[str, Annotated[int, Field(ge=0, le=20)]] | None = None
    seen: SeenGuest | None = None


class ManualRsvpIn(BaseModel):  # Q25: el salón confirma o declina desde B03 con la misma regla
    action: Literal["CONFIRM", "DECLINE"]
    dish: str | None = Field(default=None, pattern=r"^[A-Z0-9_]{1,20}$")
    seen: SeenGuest | None = None


# ---------- Fase 4 · croquis (Operativo §2.4, B02) ----------
Metres = Annotated[Decimal, Field(ge=0, max_digits=6, decimal_places=2)]
Side = Annotated[Decimal, Field(ge=Decimal("0.3"), le=100, max_digits=6, decimal_places=2)]


class Placement(BaseModel):
    """Un rectángulo (o un círculo de diámetro `length_m`) por su centro, en metros desde la esquina del recinto."""
    x_m: Metres
    y_m: Metres
    length_m: Side
    width_m: Side
    rotation_deg: int = Field(default=0, ge=0, le=359)


TableNumber = Annotated[int, Field(ge=1, le=9999)]


class LayoutTable(Placement):
    number: TableNumber
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60, pattern=NO_NUL)] | None = None
    shape: TableShape
    seats: int = Field(ge=1, le=40)

    @model_validator(mode="after")
    def round_is_a_circle(self):
        if self.shape == TableShape.ROUND and self.length_m != self.width_m:
            raise ValueError("Una mesa redonda tiene el mismo largo y ancho")
        return self


class LayoutElement(Placement):
    kind: Literal["STAGE", "DANCE_FLOOR", "BAR", "ENTRANCE"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=NO_NUL)]


class SaveId(BaseModel):
    """Quién guarda (una pantalla abierta) y su número de guardado, que solo sube."""
    screen: uuid.UUID
    seq: int = Field(ge=1, le=2**31 - 1)


class LayoutIn(BaseModel):
    version: int = Field(ge=0)
    save: SaveId | None = None
    tables: list[LayoutTable] = Field(max_length=300)
    removed: list[TableNumber] = Field(default=[], max_length=300)
    elements: list[LayoutElement] = Field(default=[], max_length=30)

    @model_validator(mode="after")
    def one_row_per_table(self):
        numbers = [t.number for t in self.tables] + self.removed
        if len(numbers) != len(set(numbers)):
            raise ValueError("Hay dos mesas con el mismo número")
        return self


class SeatingIn(BaseModel):
    guest_ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)
    table_number: int | None = Field(ge=1, le=9999)  # None: sin mesa
    seen: dict[uuid.UUID, int | None] | None = None  # la mesa donde la pantalla ve a cada fila


# ---------- Fase 4 · puerta (Operativo §2.5, §4; D01-D03) ----------
class CheckInEntry(BaseModel):
    id: uuid.UUID  # lo genera el teléfono
    guest_id: uuid.UUID
    people: int = Field(ge=1, le=20)
    method: CheckInMethod
    gate: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=NO_NUL)]
    entered_at: AwareDatetime


class VoidEntry(BaseModel):
    id: uuid.UUID  # la entrada que se anula
    guest_id: uuid.UUID


class CheckInsIn(BaseModel):
    device_id: uuid.UUID
    entries: list[CheckInEntry] = Field(max_length=200)
    voids: list[VoidEntry] = Field(default=[], max_length=200)
