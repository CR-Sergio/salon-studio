"""Módulos contratables, funciones en desarrollo, límites y consumo (DEC 06/11/2026).

- Módulos contratados: por tenant (`tenants.modules`). CORE siempre está activo.
- Funciones en desarrollo: banderas globales por entorno (`FEATURES_DISABLED`), separadas de lo contratado.
  Un módulo funciona solo si está contratado Y no está apagado en este entorno.
- Apagar un módulo no borra datos: solo bloquea su uso.
"""
import os
import uuid
from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.models import Module, Tenant, UsageEvent, UsageKind, User
from app.security import current_user

# Lo que no está terminado se esconde por entorno (Fases 3 y 4 todavía no existen)
FEATURES_DISABLED = {
    m.strip() for m in os.environ.get("FEATURES_DISABLED", "WHATSAPP_COMERCIAL,WHATSAPP_INVITADOS,CROQUIS_2D,CHECKIN_QR").split(",") if m.strip()
}
ALL_MODULES = [m.value for m in Module]
LIMIT_FIELD = {UsageKind.RENDER: "max_renders_month", UsageKind.WHATSAPP_MESSAGE: "max_whatsapp_month"}


def contracted(tenant: Tenant) -> list[str]:
    return ["CORE", *[m for m in ALL_MODULES if m in (tenant.modules or [])]]


def effective(tenant: Tenant) -> list[str]:
    return [m for m in contracted(tenant) if m not in FEATURES_DISABLED]


def why_off(tenant: Tenant | None, module: Module) -> dict | None:
    """Por qué no funciona un módulo: no está contratado, o está apagado en este entorno. None si funciona."""
    if tenant is None or module.value not in contracted(tenant):
        return {"code": "MODULE_NOT_ENABLED", "module": module.value, "message": "Esta función no está incluida en tu plan. Contacta a Salón Studio para activarla."}
    if module.value in FEATURES_DISABLED:
        return {"code": "FEATURE_IN_DEVELOPMENT", "module": module.value, "message": "Esta función todavía está en desarrollo."}
    return None


def require_module(module: Module):
    """Capa 1 (backend): sin el módulo responde 403 con código MODULE_NOT_ENABLED."""

    def check(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
        tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
        if off := why_off(tenant, module):
            raise HTTPException(status.HTTP_403_FORBIDDEN, off)
        return user

    return check


def month_start_utc(db: Session, tenant: Tenant) -> datetime:
    """Inicio del mes en curso en la zona del tenant (DEC zona horaria), expresado como instante."""
    tz = ZoneInfo(tenant.timezone or clock.DEFAULT_TIMEZONE)
    first = clock.tenant_today(db, tenant.id).replace(day=1)
    return datetime.combine(first, time.min, tzinfo=tz)


def usage_this_month(db: Session, tenant: Tenant, kind: UsageKind) -> int:
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
        UsageEvent.tenant_id == tenant.id, UsageEvent.kind == kind, UsageEvent.created_at >= month_start_utc(db, tenant)))


def lock_tenant(db: Session, tenant_id: uuid.UUID) -> Tenant:
    """Bloquea la fila del tenant hasta el commit: dos altas simultáneas no pueden pasar juntas un límite."""
    # FOR NO KEY UPDATE: no choca con el candado que cualquier INSERT toma en tenants por su llave foránea (sería un interbloqueo)
    return db.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update(key_share=True).execution_options(populate_existing=True))


def check_quota(db: Session, tenant_id: uuid.UUID, kind: UsageKind, quantity: int = 1) -> None:
    """Límite mensual del plan (P-32): 429 con código QUOTA_EXCEEDED. Quien consume debe registrar en la misma transacción."""
    tenant = lock_tenant(db, tenant_id)
    limit = getattr(tenant, LIMIT_FIELD[kind])
    if limit is not None and usage_this_month(db, tenant, kind) + quantity > limit:
        what = "renders" if kind == UsageKind.RENDER else "mensajes de WhatsApp"
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "QUOTA_EXCEEDED", "kind": kind.value, "limit": limit,
            "message": f"Llegaste al límite de {limit} {what} de este mes de tu plan.",
        })


def record_usage(db: Session, tenant_id: uuid.UUID, kind: UsageKind, ref_id: uuid.UUID | None = None, quantity: int = 1,
                 at: datetime | None = None) -> None:
    """`at`: cuándo cuenta. Una devolución lleva la fecha del cobro, para que descuente del mismo mes."""
    db.add(UsageEvent(tenant_id=tenant_id, kind=kind, ref_id=ref_id, quantity=quantity, created_at=at or clock.now_utc()))


def check_count_limit(current: int, limit: int | None, what: str) -> None:
    """Límites de cantidad (usuarios, recintos): 409 con código LIMIT_REACHED."""
    if limit is not None and current >= limit:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "LIMIT_REACHED", "message": f"Tu plan permite hasta {limit} {what}.",
        })
