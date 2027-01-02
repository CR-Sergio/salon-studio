"""Personalización por empresa (DEC 23/12/2026) · la usa solo el PLATFORM_OWNER.

Una sola lectura y una sola escritura para todo lo que cambia entre empresas. El PATCH recibe las secciones que
cambiaron y las guarda juntas o ninguna. Dentro de cada una solo viene lo que cambió: el salón (A07, A08) u otra persona
pueden editar lo mismo al mismo tiempo y lo que no se tocó no se pisa. Los datos de clientes (leads, cotizaciones, eventos) no pasan por aquí.
"""
import hashlib
import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock, modules
from app.branding import LOGO_MAX_BYTES, LogoError, company_colors, normalize_logo, palette
from app.company_templates import TEMPLATES
from app.db import get_db
from app.models import (BusinessRules, CatalogCategory, ChargeUnit, DecorationCatalog, EventType, LeadStage, Location, Module, Tenant,
                        TenantConfigChange, TenantSettings, User, UserRole, WaChannel)
from app.pricing import LEGAL_HOLIDAYS, default_rules
from app.routers.business_rules import get_rules
from app.routers.platform import Limits, TenantAdminOut, _out, _staff_count, _tenant, _tz
from app.schemas import INT4_MAX, BusinessRulesIn, BusinessRulesOut, Money, PlainText
from app.security import check_password_length, hash_password, platform_owner
from app.tenant_settings import brand_of, event_types_of, settings_of, stage_labels_of

router = APIRouter(prefix="/api/v1/platform", tags=["Plataforma · Personalización"])
public = APIRouter(prefix="/api/v1/public/brand", tags=["Público (marca)"])
STAFF = (UserRole.ADMIN, UserRole.SALES)
CATALOG_MAX = 500


def _website(value: str) -> str:
    value = value.strip()
    if not value:
        return value
    scheme, sep, rest = value.partition("://")
    url = f"{scheme.lower()}://{rest}" if sep else f"https://{value}"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or "." not in (parts.hostname or "") or "@" in parts.netloc or re.search(r"\s", url):
        raise ValueError("Escribe el sitio web como miempresa.com")
    return url


def _text(max_length: int, min_length: int = 0):
    """Sin espacios en las orillas (y se mide así: «   » es vacío). PostgreSQL no guarda el carácter NUL."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length, pattern=r"^[^\x00]*$")]


def _one_line(value: str) -> str:
    return " ".join(value.split())


Text60 = Annotated[_text(60), AfterValidator(_one_line)]
Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
Label = _text(40, 1)
Password = Annotated[str, Field(min_length=8, max_length=200), AfterValidator(check_password_length)]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def changes(self) -> dict:
        return self.model_dump(exclude_unset=True)


class CompanyIn(_Section):
    name: Annotated[_text(200, 1), AfterValidator(_one_line)] | None = None
    timezone: Annotated[str, AfterValidator(_tz)] | None = None
    contact_phone: _text(40) | None = None
    contact_email: EmailStr | None = None
    website: Annotated[_text(190), AfterValidator(_website)] | None = None

    @model_validator(mode="after")
    def _required(self):
        if any(k in self.model_fields_set and not getattr(self, k) for k in ("name", "timezone")):
            raise ValueError("El nombre y la zona horaria no pueden quedar vacíos")
        return self


class BrandIn(_Section):
    brand_name: Text60 | None = None
    tagline: Text60 | None = None
    primary_color: Color | None = None
    dark_color: Color | None = None
    proposal_note: _text(600) | None = None


class EventTypeIn(_Section):
    code: EventType
    label: Label = None
    active: bool = None


class CrmIn(_Section):
    event_types: list[EventTypeIn] | None = Field(default=None, max_length=len(EventType))
    stage_labels: dict[LeadStage, Label] | None = None


class PlanIn(Limits, _Section):
    modules: dict[Module, bool] | None = None  # solo los que se contratan o se quitan


class _Row(_Section):
    """Sin `id` es una fila nueva y trae lo obligatorio; con `id` trae solo lo que cambió."""
    REQUIRED: ClassVar[tuple[str, ...]]
    id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _complete(self):
        for key in self.REQUIRED:
            if getattr(self, key) is None and (self.id is None or key in self.model_fields_set):
                raise ValueError(f"Falta un dato obligatorio: {key}")
        return self

    def values(self) -> dict:
        return self.model_dump(exclude={"id"}, exclude_unset=True)


class LocationRow(_Row):
    REQUIRED = ("name",)
    name: _text(200, 1) | None = None
    address: _text(500) | None = None
    banquet_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)
    cocktail_capacity: int | None = Field(default=None, ge=0, le=INT4_MAX)


class CatalogRow(_Row):
    REQUIRED = ("category", "item_name", "sku", "charge_unit", "unit_price")
    category: CatalogCategory | None = None
    item_name: _text(200, 1) | None = None
    sku: _text(50, 1) | None = None
    charge_unit: ChargeUnit | None = None
    unit_price: Money | None = None
    available_in_quoter: bool = True
    archived: bool = False


class UserRow(_Row):
    REQUIRED = ("full_name", "email", "role")
    full_name: _text(200, 1) | None = None
    email: EmailStr | None = None
    role: Literal[UserRole.ADMIN, UserRole.SALES] | None = None
    password: Password | None = None  # obligatoria al crear; en un usuario existente la cambia

    @model_validator(mode="after")
    def _new_needs_password(self):
        if self.id is None and not self.password:
            raise ValueError("Un usuario nuevo necesita una contraseña inicial")
        return self


class ConfigIn(_Section):
    company: CompanyIn | None = None
    brand: BrandIn | None = None
    crm: CrmIn | None = None
    rules: dict[str, Any] | None = None  # campos de BusinessRulesIn que cambiaron; {} las marca revisadas
    plan: PlanIn | None = None
    locations: list[LocationRow] | None = Field(default=None, max_length=100)
    catalog: list[CatalogRow] | None = Field(default=None, max_length=CATALOG_MAX)
    users: list[UserRow] | None = Field(default=None, max_length=100)


class LocationRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    address: str | None
    banquet_capacity: int | None
    cocktail_capacity: int | None


class CatalogRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    category: CatalogCategory
    item_name: str
    sku: str
    charge_unit: ChargeUnit
    unit_price: Decimal
    available_in_quoter: bool


class UserRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    full_name: str
    email: str
    role: UserRole


class CheckOut(BaseModel):
    section: str
    done: bool
    reviewed: bool  # alguien la guardó después de la plantilla
    detail: str


class ChangeOut(BaseModel):
    sections: list[str]
    user: str | None
    created_at: datetime


class ConfigOut(BaseModel):
    tenant: TenantAdminOut
    company: dict
    brand: dict
    crm: dict
    rules: BusinessRulesOut
    legal_holidays: dict[str, str]  # clave → nombre, para excluir los que no aplican
    locations: list[LocationRowOut]
    catalog: list[CatalogRowOut]
    users: list[UserRowOut]
    checklist: list[CheckOut]
    last_change: ChangeOut | None


class TemplateOut(BaseModel):
    key: str
    name: str
    description: str
    icon: str
    primary_color: str
    dark_color: str
    modules: list[str]
    catalog_items: int


class ApplyIn(BaseModel):
    """Una plantilla de giro o la configuración de otra empresa. Solo una de las dos."""
    model_config = ConfigDict(extra="forbid")
    template: PlainText | None = None
    from_tenant_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_source(self):
        if (self.template is None) == (self.from_tenant_id is None):
            raise ValueError("Elige una plantilla o una empresa de la cual copiar")
        return self


def _writable_settings(db: Session, tenant_id: uuid.UUID) -> TenantSettings:
    s = db.get(TenantSettings, tenant_id)
    if s is None:
        s = TenantSettings(tenant_id=tenant_id, event_types={}, stage_labels={})
        db.add(s)
    return s


RESET_BY = {"template": {"brand", "plan", "crm", "rules"}, "copy": {"plan", "crm", "rules"}}


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _missing_measures(t: Tenant, locations: list) -> str:
    """Sin largo y ancho no hay croquis (DEC «Recinto sin medidas»); se capturan en el portal de la empresa, no aquí."""
    if Module.CROQUIS_2D.value not in modules.contracted(t):
        return ""
    names = [l.name for l in locations if not (l.length_m and l.width_m)]
    if not names:
        return ""
    more = f" y {len(names) - 1} más" if len(names) > 1 else ""
    return f"Falta el largo y ancho de «{names[0]}»{more} para el croquis: la empresa los captura en Recintos, desde su portal"


def _checklist(db: Session, t: Tenant, s: TenantSettings, locations: list, catalog: list, users: list) -> list[CheckOut]:
    ready = sum(1 for i in catalog if i.available_in_quoter)
    touched: set[str] = set()
    for sections in db.scalars(select(TenantConfigChange.sections).where(TenantConfigChange.tenant_id == t.id).order_by(TenantConfigChange.created_at)):
        # una plantilla o una copia pone valores que nadie ha revisado
        touched = touched - RESET_BY.get(sections[0], set()) if sections[0] in RESET_BY else touched | set(sections)
    channel = db.scalar(select(WaChannel.id).where(WaChannel.tenant_id == t.id, WaChannel.enabled.is_(True)).limit(1))
    wants_whatsapp = {Module.WHATSAPP_COMERCIAL.value, Module.WHATSAPP_INVITADOS.value} & set(modules.contracted(t))
    unmeasured = _missing_measures(t, locations)
    rows = [
        ("company", bool(s.contact_phone or s.contact_email), "Nombre y contacto listos", "Falta el teléfono o el correo de contacto"),
        ("brand", bool(s.logo_version) or "brand" in touched, "Marca propia", "Falta el logo o revisar los colores"),
        ("plan", True, f"{_count(len(modules.contracted(t)) - 1, 'módulo', 'módulos')} además del núcleo", ""),
        ("crm", True, "Tipos de evento y etapas listos", ""),
        ("rules", "rules" in touched, "Reglas revisadas", "Reglas iniciales sin revisar"),
        ("locations", bool(locations) and not unmeasured, _count(len(locations), "recinto", "recintos"), unmeasured or "Falta dar de alta un recinto"),
        ("catalog", ready > 0, f"{ready} de {_count(len(catalog), 'concepto listo', 'conceptos listos')} para cotizar",
         "Los conceptos con precio están ocultos del cotizador" if any(i.unit_price > 0 for i in catalog) else "Ningún concepto tiene precio: no se puede cotizar"),
        ("users", any(u.role == UserRole.ADMIN for u in users), _count(len(users), "usuario", "usuarios"), "Falta un usuario de Gerencia General"),
    ]
    if wants_whatsapp:
        rows.append(("whatsapp", channel is not None, "Canal conectado", "Falta conectar el número de WhatsApp"))
    return [CheckOut(section=name, done=done, reviewed=name in touched, detail=yes if done else no) for name, done, yes, no in rows]


def _config_out(db: Session, t: Tenant) -> ConfigOut:
    rules = get_rules(db, t.id)
    s = settings_of(db, t.id)
    locations = db.scalars(select(Location).where(Location.tenant_id == t.id).order_by(Location.name)).all()
    catalog = db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == t.id, DecorationCatalog.archived_at.is_(None))
                         .order_by(DecorationCatalog.category, DecorationCatalog.item_name)).all()
    users = db.scalars(select(User).where(User.tenant_id == t.id, User.role.in_(STAFF)).order_by(User.created_at, User.full_name)).all()
    last = db.execute(select(TenantConfigChange, User.full_name).outerjoin(User, User.id == TenantConfigChange.user_id)
                      .where(TenantConfigChange.tenant_id == t.id).order_by(TenantConfigChange.created_at.desc()).limit(1)).first()
    brand = brand_of(t, s)
    primary, dark = company_colors(s.primary_color, s.dark_color)
    return ConfigOut(
        tenant=_out(db, t),
        company={"name": t.name, "timezone": t.timezone, "contact_phone": s.contact_phone, "contact_email": s.contact_email, "website": s.website},
        brand={"brand_name": brand.name, "tagline": brand.tagline, "primary_color": primary,
               "dark_color": dark, "proposal_note": s.proposal_note, "palette": brand.palette, "logo_url": brand.logo_url},
        crm={"event_types": event_types_of(s), "stage_labels": stage_labels_of(s)},
        rules=BusinessRulesOut.model_validate(rules), legal_holidays=LEGAL_HOLIDAYS, locations=locations, catalog=catalog, users=users,
        checklist=_checklist(db, t, s, locations, catalog, users),
        last_change=ChangeOut(sections=last[0].sections, user=last[1], created_at=last[0].created_at) if last else None)


def _own_rows(db: Session, model, tenant_id: uuid.UUID, rows: list, what: str) -> dict:
    """Las filas existentes que manda el formulario. Un id de otra empresa es un 404, no una fila nueva."""
    ids = [r.id for r in rows if r.id]
    if len(set(ids)) != len(ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{what}: hay una fila repetida")
    found = {r.id: r for r in db.scalars(select(model).where(model.id.in_(ids), model.tenant_id == tenant_id))}
    if len(found) != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what}: una fila no es de esta empresa o ya no existe")
    return found


def _save_locations(db: Session, t: Tenant, rows: list[LocationRow]) -> None:
    found = _own_rows(db, Location, t.id, rows, "Recintos")
    count = db.scalar(select(func.count()).select_from(Location).where(Location.tenant_id == t.id))
    for row in rows:
        data = row.values()
        if row.id:
            for key, value in data.items():
                setattr(found[row.id], key, value)
        else:
            modules.check_count_limit(count, t.max_locations, "recintos")
            db.add(Location(tenant_id=t.id, **data))
            count += 1


def _save_catalog(db: Session, t: Tenant, rows: list[CatalogRow]) -> None:
    found = _own_rows(db, DecorationCatalog, t.id, rows, "Catálogo")
    # primero se sueltan las claves (los que se quitan y los que cambian la suya): el índice único no es diferible
    for row in rows:
        if (item := found.get(row.id)) is None:
            continue
        if item.archived_at is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Alguien más quitó el concepto «{item.item_name}» del catálogo. Descarta ese cambio o recarga la página")
        if row.archived:
            item.archived_at = clock.now_utc()  # se archiva, no se borra: las cotizaciones lo referencian (DEC)
        elif row.values().get("sku", item.sku) != item.sku:
            item.sku = f"~{item.id}"
    db.flush()
    for row in rows:
        data = row.values()
        data.pop("archived", None)
        item = found.get(row.id)
        price = data.get("unit_price", item.unit_price if item else 0)
        if not price and {"unit_price", "available_in_quoter"} & data.keys():
            data["available_in_quoter"] = False  # sin precio no se cotiza, aunque el precio lo haya quitado otra persona
        if item is None:
            if not row.archived:
                db.add(DecorationCatalog(tenant_id=t.id, **data))
            continue
        for key, value in data.items():
            setattr(item, key, value)


def _save_users(db: Session, t: Tenant, rows: list[UserRow]) -> None:
    found = _own_rows(db, User, t.id, rows, "Usuarios")
    if any(u.role not in STAFF for u in found.values()):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuarios: una fila no es de esta empresa o ya no existe")
    count = _staff_count(db, t)
    for row in rows:
        user = found.get(row.id)
        if user is None:
            modules.check_count_limit(count, t.max_users, "usuarios")
            db.add(User(tenant_id=t.id, email=row.email.lower(), full_name=row.full_name, role=row.role, password_hash=hash_password(row.password)))
            count += 1
            continue
        email, role = (row.email or user.email).lower(), row.role or user.role
        if row.password or user.role != role or user.email != email:
            user.session_version = (user.session_version or 0) + 1  # sus sesiones abiertas dejan de valer
        user.email, user.full_name, user.role = email, row.full_name or user.full_name, role
        if row.password:
            user.password_hash = hash_password(row.password)
    db.flush()
    if not db.scalar(select(User.id).where(User.tenant_id == t.id, User.role == UserRole.ADMIN).limit(1)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La empresa necesita al menos un usuario de Gerencia General")


def _save_plan(t: Tenant, plan: PlanIn) -> None:
    data = plan.changes()
    switch = {m.value: on for m, on in (data.pop("modules", None) or {}).items() if m != Module.CORE}
    if switch:
        t.modules = [m for m in t.modules or [] if switch.get(m, True)] + [m for m, on in switch.items() if on and m not in (t.modules or [])]
    for key, value in data.items():
        setattr(t, key, value)


def _merged_rules(rules, sent: dict) -> dict:
    """Lo guardado más lo que cambió, validado junto: los pagos suman 100 y los plazos van en orden (Operativo §3.1)."""
    now = BusinessRulesOut.model_validate(rules).model_dump(mode="json", exclude={"updated_at"})
    try:
        return BusinessRulesIn.model_validate({**now, **sent}).model_dump(mode="json")
    except ValidationError as e:
        raise RequestValidationError([{**err, "loc": ("body", "rules", *err["loc"])} for err in e.errors()])


def _save_rules(rules, values: dict) -> None:
    for key, value in values.items():
        setattr(rules, key, value)


def _save_company_and_brand(t: Tenant, s: TenantSettings, body: ConfigIn) -> None:
    company = body.company.changes() if body.company else {}
    for key in ("name", "timezone"):
        if key in company:
            setattr(t, key, company.pop(key))
    brand = body.brand.changes() if body.brand else {}
    if brand.keys() & {"primary_color", "dark_color"}:  # se guardan juntos: el que no se tocó es el que se veía en la pantalla
        s.primary_color, s.dark_color = company_colors(s.primary_color, s.dark_color)
    for key, value in {**company, **brand}.items():
        setattr(s, key, value if key == "tagline" else value or None)  # una frase vacía es «sin frase», no «la de fábrica»


def _save_crm(s: TenantSettings, crm: CrmIn) -> None:
    if crm.event_types is not None:
        saved = {t["code"]: {"label": t["label"], "active": t["active"]} for t in event_types_of(s)}
        s.event_types = {**(s.event_types or {}), **{e.code.value: {**saved[e.code.value], **e.model_dump(exclude={"code"}, exclude_unset=True)}
                                                     for e in crm.event_types}}
    if crm.stage_labels is not None:
        labels = {**stage_labels_of(s), **{k.value: v for k, v in crm.stage_labels.items()}}
        if len({v.casefold() for v in labels.values()}) != len(labels):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Dos etapas del CRM no pueden llamarse igual")
        s.stage_labels = labels


def apply_template(db: Session, t: Tenant, key: str) -> None:
    template = TEMPLATES.get(key)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plantilla no encontrada")
    s = _writable_settings(db, t.id)
    for field, value in template["brand"].items():
        setattr(s, field, value)
    s.event_types = {k.value: dict(v) for k, v in template["event_types"].items()}
    s.stage_labels = dict(template["stage_labels"])
    t.modules = [m.value for m in template["modules"]]
    _save_rules(_rules_row(db, t.id), {**default_rules(), **template["rules"]})
    _add_missing_items(db, t, template["catalog"])


def _rules_row(db: Session, tenant_id: uuid.UUID):
    """Las reglas dentro de la transacción en curso y con candado (A07 las edita también): get_rules hace commit al crearlas."""
    db.execute(insert(BusinessRules).values(tenant_id=tenant_id, **default_rules()).on_conflict_do_nothing())
    return db.scalar(select(BusinessRules).where(BusinessRules.tenant_id == tenant_id).with_for_update().execution_options(populate_existing=True))


def _add_missing_items(db: Session, t: Tenant, items) -> None:
    """Conceptos sin precio y fuera del cotizador. Lo que la empresa ya tiene con ese SKU no se toca."""
    have = set(db.scalars(select(DecorationCatalog.sku).where(DecorationCatalog.tenant_id == t.id, DecorationCatalog.archived_at.is_(None))))
    for category, name, sku, unit in items:
        if sku not in have:
            db.add(DecorationCatalog(tenant_id=t.id, category=category, item_name=name, sku=sku, charge_unit=unit,
                                     unit_price=Decimal(0), available_in_quoter=False))


def copy_from(db: Session, t: Tenant, source: Tenant) -> None:
    """Copia cómo trabaja otra empresa, no lo que es suyo: ni marca, ni contacto, ni precios, ni cupones."""
    if source.id == t.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Elige otra empresa")
    source_rules = db.scalar(select(BusinessRules).where(BusinessRules.tenant_id == source.id))
    src, dst = settings_of(db, source.id), _writable_settings(db, t.id)
    dst.event_types, dst.stage_labels = dict(src.event_types or {}), dict(src.stage_labels or {})
    t.modules = list(source.modules or [])
    values = BusinessRulesOut.model_validate(source_rules).model_dump(mode="json") if source_rules else default_rules()
    own = _rules_row(db, t.id)
    _save_rules(own, {k: v for k, v in values.items() if k not in ("updated_at", "extra_guest_price", "custom_holidays")})
    items = db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == source.id, DecorationCatalog.archived_at.is_(None)))
    _add_missing_items(db, t, [(i.category, i.item_name, i.sku, i.charge_unit) for i in items])


def _log(db: Session, t: Tenant, user: User, sections: list[str]) -> None:
    db.add(TenantConfigChange(tenant_id=t.id, user_id=user.id, sections=sections))


def start_from_template(db: Session, t: Tenant, key: str, user: User) -> None:
    apply_template(db, t, key)
    _log(db, t, user, ["template"])


@router.get("/company-templates", response_model=list[TemplateOut], summary="Plantillas por giro para una empresa nueva")
def list_templates(_: User = Depends(platform_owner)):
    return [TemplateOut(key=k, name=v["name"], description=v["description"], icon=v["icon"], **v["brand"],
                        modules=[m.value for m in v["modules"]], catalog_items=len(v["catalog"])) for k, v in TEMPLATES.items()]


@router.get("/palette", response_model=dict[str, str], summary="Paleta que sale de dos colores de marca (vista previa)")
def preview_palette(primary: Color, dark: Color, _: User = Depends(platform_owner)):
    return palette(primary, dark)


@router.get("/tenants/{tenant_id}/config", response_model=ConfigOut, summary="Toda la personalización de una empresa")
def read_config(tenant_id: uuid.UUID, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    return _config_out(db, _tenant(db, tenant_id))


@router.patch("/tenants/{tenant_id}/config", response_model=ConfigOut, summary="Guarda las secciones que cambiaron, todas o ninguna")
def save_config(tenant_id: uuid.UUID, body: ConfigIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    _tenant(db, tenant_id)
    t = modules.lock_tenant(db, tenant_id)
    if body.plan:
        _save_plan(t, body.plan)  # antes que recintos y usuarios: sus límites salen de aquí
    if body.company or body.brand or body.crm:
        s = _writable_settings(db, t.id)
        _save_company_and_brand(t, s, body)
        if body.crm:
            _save_crm(s, body.crm)
    if body.rules is not None:
        rules = _rules_row(db, t.id)
        _save_rules(rules, _merged_rules(rules, body.rules))
    try:
        if body.locations is not None:
            _save_locations(db, t, body.locations)
        if body.catalog is not None:
            _save_catalog(db, t, body.catalog)
        if body.users is not None:
            _save_users(db, t, body.users)
        sections = [name for name in ConfigIn.model_fields if getattr(body, name) is not None]
        if sections:
            _log(db, t, user, sections)
        db.flush()
    except IntegrityError as e:
        return _conflict(db, tenant_id, body, e)
    db.commit()
    return _config_out(db, t)


def _conflict(db: Session, tenant_id: uuid.UUID, body: ConfigIn, e: IntegrityError) -> JSONResponse:
    """`loc` señala el renglón de lo que se mandó, como en un 422; la pantalla pone su nombre y lleva a él."""
    db.rollback()
    name = str(getattr(getattr(e.orig, "diag", None), "constraint_name", "") or "")
    if "sku" in name:
        return JSONResponse({"detail": "Ya existe un concepto con ese SKU", **_sku_clash(db, tenant_id, body.catalog or [])}, status.HTTP_409_CONFLICT)
    return JSONResponse({"detail": "Ya existe un usuario con ese correo", **_email_clash(db, body.users or [])}, status.HTTP_409_CONFLICT)


def _sku_clash(db: Session, tenant_id: uuid.UUID, rows: list[CatalogRow]) -> dict:
    live = {i.id: i for i in db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == tenant_id, DecorationCatalog.archived_at.is_(None)))}
    released = {r.id for r in rows if r.id and (r.archived or r.sku is not None)}
    taken = {i.sku: i.item_name for i in live.values() if i.id not in released}
    for index, row in enumerate(rows):
        if row.archived or row.sku is None:
            continue
        if row.sku in taken:
            return {"loc": ["body", "catalog", index, "sku"], "used_by": taken[row.sku]}
        taken[row.sku] = row.item_name or live[row.id].item_name
    return {}


def _email_clash(db: Session, rows: list[UserRow]) -> dict:
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if email := (row.email or "").lower():
            if email in seen or db.scalar(select(User.id).where(User.email == email, User.id.is_distinct_from(row.id))):
                return {"loc": ["body", "users", index, "email"]}
            seen.add(email)
    return {}


@router.post("/tenants/{tenant_id}/config/apply", response_model=ConfigOut, summary="Aplica una plantilla o copia la forma de trabajar de otra empresa")
def apply(tenant_id: uuid.UUID, body: ApplyIn, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    _tenant(db, tenant_id)
    t = modules.lock_tenant(db, tenant_id)
    if body.template:
        start_from_template(db, t, body.template, user)
    else:
        copy_from(db, t, _tenant(db, body.from_tenant_id))
        _log(db, t, user, ["copy"])
    db.commit()
    return _config_out(db, t)


@router.put("/tenants/{tenant_id}/logo", response_model=ConfigOut, summary="Sube el logo (PNG, JPG o WebP, hasta 3 MB)")
def upload_logo(tenant_id: uuid.UUID, file: UploadFile = File(...), user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    t = _tenant(db, tenant_id)
    try:
        png = normalize_logo(file.file.read(LOGO_MAX_BYTES + 1))
    except LogoError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e))
    modules.lock_tenant(db, t.id)
    s = _writable_settings(db, t.id)
    s.logo_png, s.logo_version = png, hashlib.sha256(png).hexdigest()[:16]
    _log(db, t, user, ["logo"])
    db.commit()
    return _config_out(db, t)


@router.delete("/tenants/{tenant_id}/logo", response_model=ConfigOut, summary="Quita el logo")
def delete_logo(tenant_id: uuid.UUID, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    t = _tenant(db, tenant_id)
    modules.lock_tenant(db, t.id)
    s = _writable_settings(db, t.id)
    s.logo_png = s.logo_version = None
    _log(db, t, user, ["logo"])
    db.commit()
    return _config_out(db, t)


@public.get("/{tenant_id}/{version}", summary="Logo de la empresa (lo ven el portal, B04 y el acceso del anfitrión)",
            response_class=Response, responses={200: {"content": {"image/png": {}}}})
def logo(tenant_id: uuid.UUID, version: str, db: Session = Depends(get_db)):
    s = db.get(TenantSettings, tenant_id)
    if s is None or s.logo_png is None or s.logo_version != version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Logo no encontrado")
    return Response(s.logo_png, media_type="image/png", headers={"Cache-Control": "public, max-age=31536000, immutable"})
