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


def tenant_today(db: Session, tenant_id: uuid.UUID) -> date:
    from app.models import Tenant

    return today_in(db.scalar(select(Tenant.timezone).where(Tenant.id == tenant_id)) or DEFAULT_TIMEZONE)
