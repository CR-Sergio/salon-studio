"""Cierre y cancelación del evento (SPRINT11B_DISENO §3, §5.2, §5.3 · Operativo §2.6, §3.1 · P-42, Q13, Q14, Q29-Q32).

Funciones puras: `routers/closure.py` toma los candados, llama aquí y guarda.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.pricing import money, percent_of, refund_percentage

SURVEY_HOUR = time(10, 0)  # A10: "programada para mañana a las 10:00"
RETENTION_DAYS = 90  # P-45
SURVEY_MAX_DAYS = 7  # MrM 22/12/2026


@dataclass(frozen=True)
class CancellationQuote:
    days_before: int
    refund_percentage: Decimal
    paid_total: Decimal
    refund_amount: Decimal


def cancellation_quote(policy: list[dict] | None, event_date: date, today: date, paid_total: Decimal) -> CancellationQuote:
    """Operativo §3.1: el porcentaje del tramo por días de anticipación, sobre lo pagado."""
    days = (event_date - today).days
    percentage = refund_percentage(policy or [], days)
    return CancellationQuote(days, percentage, money(paid_total), percent_of(paid_total, percentage))


@dataclass(frozen=True)
class ClosureLine:
    """Un cargo del cierre con copia del insumo (como QUOTATION_ITEMS). `catalog_item_id` None = el excedente de invitados."""
    catalog_item_id: str | None
    name: str
    charge_unit: str
    quantity: Decimal
    unit_price: Decimal

    @property
    def total(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass(frozen=True)
class Terms:
    """Lo que la cotización congeló al enviarse (breakdown_json) y el aforo contratado del evento."""
    contracted: int | None
    tolerance_guests: int
    extra_guest_price: Decimal
    tax_percentage: Decimal

    @property
    def threshold(self) -> int | None:
        return None if self.contracted is None else self.contracted + self.tolerance_guests


def terms(breakdown: dict | None, contracted: int | None) -> Terms:
    tolerance, tax = (breakdown or {}).get("tolerance") or {}, (breakdown or {}).get("tax") or {}
    return Terms(contracted, int(tolerance.get("guests") or 0), Decimal(str(tolerance.get("extra_guest_price") or 0)),
                 Decimal(str(tax.get("percentage") or 0)))


@dataclass(frozen=True)
class Closure:
    attendance: int
    terms: Terms
    excess_guests: int
    lines: tuple[ClosureLine, ...]
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    confirmed_persons: int

    def as_json(self) -> dict:
        """Lo que se guarda en events.closure_json y lo que pinta A10 (importes como texto, sin perder centavos)."""
        return {"attendance": self.attendance, "contracted": self.terms.contracted, "tolerance_guests": self.terms.tolerance_guests,
                "threshold": self.terms.threshold, "excess_guests": self.excess_guests, "extra_guest_price": str(self.terms.extra_guest_price),
                "lines": [{"catalog_item_id": line.catalog_item_id, "name": line.name, "charge_unit": line.charge_unit,
                           "quantity": str(line.quantity), "unit_price": str(line.unit_price), "total": str(line.total)} for line in self.lines],
                "subtotal": str(self.subtotal), "tax_percentage": str(self.terms.tax_percentage), "tax": str(self.tax),
                "total": str(self.total), "confirmed_persons": self.confirmed_persons}


def closure(t: Terms, attendance: int, extras: list[ClosureLine], confirmed_persons: int) -> Closure:
    """Q32: excedente = asistentes sobre contratados + tolerancia, al precio congelado; los extras, al precio del día del cierre."""
    excess = max(0, attendance - t.threshold) if t.threshold is not None else 0
    lines = [ClosureLine(None, "Invitados sobre la tolerancia", "POR_PERSONA", Decimal(excess), t.extra_guest_price)] if excess else []
    lines += extras
    subtotal = money(sum((line.total for line in lines), Decimal(0)))
    tax = percent_of(subtotal, t.tax_percentage)
    return Closure(attendance, t, excess, tuple(lines), subtotal, tax, subtotal + tax, confirmed_persons)


def survey_due_at(closed_at: datetime, event_date: date, zone: ZoneInfo) -> datetime:
    """Q29: la primera 10:00 del salón después del cierre, nunca antes de las 10:00 del día siguiente al evento."""
    local = closed_at.astimezone(zone)
    day = local.date() if local.time() < SURVEY_HOUR else local.date() + timedelta(days=1)
    return datetime.combine(max(day, event_date + timedelta(days=1)), SURVEY_HOUR, tzinfo=zone)


def survey_too_late(closed_at: datetime, event_date: date, zone: ZoneInfo) -> bool:
    """MrM 22/12/2026: si el evento se cierra más de 7 días después de celebrarse, la encuesta ya no se manda."""
    return (closed_at.astimezone(zone).date() - event_date).days > SURVEY_MAX_DAYS
