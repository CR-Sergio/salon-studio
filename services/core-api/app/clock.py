"""Reloj del sistema y "hoy del tenant" (DEC 05/11/2026: zona horaria por tenant).

En Docker la hora del sistema es UTC: en México (UTC-6), después de las 18:00 `date.today()` ya es "mañana".
Toda fecha de negocio (vigencias, pagos, cupones, esquema de pagos, dashboard) sale de `tenant_today`.
Las pruebas congelan el reloj reemplazando `now_utc`; por eso se llama como `clock.now_utc()`.
"""
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

DEFAULT_TIMEZONE = "America/Mexico_City"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def today_in(tz: str) -> date:
    return now_utc().astimezone(ZoneInfo(tz)).date()


def tenant_zone(db: Session, tenant_id: uuid.UUID) -> ZoneInfo:
    """Zona del salón: toda fecha y hora que ve el usuario (bitácora, bot, errores) se convierte con esta, nunca UTC."""
    from app.models import Tenant

    return ZoneInfo(db.scalar(select(Tenant.timezone).where(Tenant.id == tenant_id)) or DEFAULT_TIMEZONE)


def tenant_today(db: Session, tenant_id: uuid.UUID) -> date:
    return now_utc().astimezone(tenant_zone(db, tenant_id)).date()
