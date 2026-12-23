"""Panel del super admin (PLATFORM_OWNER) · DEC 06/11/2026 "Módulos contratables".

Crea tenants, asigna módulos y límites y ve el consumo. El ADMIN de un salón no tiene acceso.
El procesamiento IA (proveedores de GPU) está en app/routers/ai_admin.py.
"""
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import modules
from app.db import get_db
from app.models import AiProvider, Location, Module, Tenant, UsageKind, User, UserRole
from app.routers.ai_admin import tenant_override
from app.schemas import INT4_MAX
from app.security import check_password_length, hash_password, platform_owner

router = APIRouter(prefix="/api/v1/platform", tags=["Plataforma (super admin)"])
SELLABLE = [m for m in Module if m != Module.CORE]  # CORE siempre está activo
Limit = int | None


def _tz(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError):  # "America" es una carpeta, no una zona
        raise ValueError(f"Zona horaria desconocida: {value}")
    return value


class Limits(BaseModel):
    max_renders_month: Limit = Field(default=None, ge=0, le=INT4_MAX)
    max_users: Limit = Field(default=None, ge=1, le=INT4_MAX)
    max_locations: Limit = Field(default=None, ge=0, le=INT4_MAX)
    max_whatsapp_month: Limit = Field(default=None, ge=0, le=INT4_MAX)


class UserIn(BaseModel):
    email: EmailStr
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    password: Annotated[str, Field(min_length=8, max_length=200), AfterValidator(check_password_length)]  # bcrypt: hasta 72 bytes
    role: UserRole = UserRole.ADMIN

    @field_validator("role")
    @classmethod
    def _salon_role(cls, v):
        if v == UserRole.PLATFORM_OWNER:
            raise ValueError("Un usuario de salón no puede ser PLATFORM_OWNER")
        return v


class TenantCreate(Limits):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]
    timezone: str = "America/Mexico_City"
    modules: list[Module] = []
    template: str | None = None  # DEC 23/12/2026: plantilla por giro (company_templates); manda en los módulos
    admin: UserIn

    _check_tz = field_validator("timezone")(lambda cls, v: _tz(v))


class TenantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    timezone: str | None = None
    modules: list[Module] | None = None
    max_renders_month: Limit = Field(default=None, ge=0, le=INT4_MAX)
    max_users: Limit = Field(default=None, ge=1, le=INT4_MAX)
    max_locations: Limit = Field(default=None, ge=0, le=INT4_MAX)
    max_whatsapp_month: Limit = Field(default=None, ge=0, le=INT4_MAX)
    ai_provider_override: AiProvider | None = None  # P-22: forzar un proveedor para este tenant (None = el global)

    _check_tz = field_validator("timezone")(lambda cls, v: v if v is None else _tz(v))


class TenantAdminOut(Limits):
    id: uuid.UUID
    name: str
    timezone: str
    modules: list[str]
    ai_provider_override: AiProvider | None
    users: int
    locations: int
    usage_month: dict[str, int]


def _staff_count(db: Session, t: Tenant) -> int:
    # DECISIONES.md (bucle #25): el límite del plan cuenta al personal; los anfitriones (HOST) no
    return db.scalar(select(func.count()).select_from(User).where(User.tenant_id == t.id, User.role.in_((UserRole.ADMIN, UserRole.SALES))))


def _out(db: Session, t: Tenant) -> TenantAdminOut:
    return TenantAdminOut(
        id=t.id, name=t.name, timezone=t.timezone, modules=modules.contracted(t), ai_provider_override=t.ai_provider_override,
        max_renders_month=t.max_renders_month, max_users=t.max_users, max_locations=t.max_locations, max_whatsapp_month=t.max_whatsapp_month,
        users=_staff_count(db, t),
        locations=db.scalar(select(func.count()).select_from(Location).where(Location.tenant_id == t.id)),
        usage_month={k.value: modules.usage_this_month(db, t, k) for k in UsageKind},
    )


def _tenant(db: Session, tenant_id: uuid.UUID) -> Tenant:
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tenant no encontrado")
    return t


def _create_user(db: Session, t: Tenant, body: UserIn) -> User:
    modules.lock_tenant(db, t.id)  # cuenta y alta en fila (límite del plan)
    modules.check_count_limit(_staff_count(db, t), t.max_users, "usuarios")
    user = User(tenant_id=t.id, email=body.email.lower(), full_name=body.full_name, role=body.role, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un usuario con ese correo")
    return user


@router.get("/tenants", response_model=list[TenantAdminOut], summary="Tenants con módulos, límites y consumo del mes")
def list_tenants(_: User = Depends(platform_owner), db: Session = Depends(get_db)):
    return [_out(db, t) for t in db.scalars(select(Tenant).order_by(Tenant.created_at))]


@router.post("/tenants", response_model=TenantAdminOut, status_code=status.HTTP_201_CREATED, summary="Crea un tenant con su primer usuario")
def create_tenant(body: TenantCreate, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"admin", "modules", "template"})
    t = Tenant(**data, modules=[m.value for m in body.modules if m != Module.CORE])
    db.add(t)
    db.flush()
    if body.template:
        from app.routers.company_config import start_from_template  # diferido: company_config importa este módulo
        start_from_template(db, t, body.template, user)
    _create_user(db, t, body.admin)
    db.commit()
    return _out(db, t)


@router.patch("/tenants/{tenant_id}", response_model=TenantAdminOut, summary="Cambia módulos, límites o datos del tenant")
def update_tenant(tenant_id: uuid.UUID, body: TenantUpdate, user: User = Depends(platform_owner), db: Session = Depends(get_db)):
    t = _tenant(db, tenant_id)
    data = body.model_dump(exclude_unset=True)
    if "ai_provider_override" in data:
        tenant_override(db, user, t, data.pop("ai_provider_override"))
    if "modules" in data:
        # Degradación limpia: apagar un módulo no borra datos, solo bloquea su uso
        t.modules = [m.value for m in body.modules or [] if m != Module.CORE]
        data.pop("modules")
    for key in ("name", "timezone"):
        if key in data and data[key] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} no puede quedar vacío")
    for key, value in data.items():
        setattr(t, key, value)
    db.commit()
    return _out(db, t)


@router.post("/tenants/{tenant_id}/users", status_code=status.HTTP_201_CREATED, summary="Agrega un usuario al tenant (respeta el límite)")
def add_user(tenant_id: uuid.UUID, body: UserIn, _: User = Depends(platform_owner), db: Session = Depends(get_db)):
    user = _create_user(db, _tenant(db, tenant_id), body)
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.get("/modules", summary="Módulos que se venden y los apagados en este entorno")
def list_modules(_: User = Depends(platform_owner)):
    return {"sellable": [m.value for m in SELLABLE], "in_development": sorted(modules.FEATURES_DISABLED)}
