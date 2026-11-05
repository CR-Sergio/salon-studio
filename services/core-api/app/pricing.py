"""Motor de reglas de negocio y cálculo de cotizaciones.

Fuentes: Operativo §2.2 (subtotal del catálogo activo, descuento por volumen, recargo festivo, cupón, vigencia),
Operativo §3.1 (pagos 30/40/liquidación, tolerancia de aforo, cancelación por tramos), SRS §1.1 (motor de reglas),
DEC P-9, P-11 (IVA), P-13 (no se acumulan descuentos), P-21 (bases de cálculo).
Funciones puras: no tocan la base de datos.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, ROUND_HALF_UP)


def percent_of(amount, percentage) -> Decimal:
    return money(Decimal(amount) * Decimal(percentage) / 100)


def _nth_monday(year: int, month: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(7 - first.weekday()) % 7 + 7 * (n - 1))


def official_holidays(year: int) -> list[date]:
    """Días de descanso obligatorio (Ley Federal del Trabajo, art. 74) + 31 de diciembre ("fin de año", A07)."""
    days = [
        date(year, 1, 1), _nth_monday(year, 2, 1), _nth_monday(year, 3, 3), date(year, 5, 1),
        date(year, 9, 16), _nth_monday(year, 11, 3), date(year, 12, 25), date(year, 12, 31),
    ]
    if year >= 2024 and (year - 2024) % 6 == 0:  # transmisión del Poder Ejecutivo Federal
        days.append(date(year, 10, 1))
    return sorted(days)


def default_rules(today: date | None = None) -> dict:
    """Valores iniciales de BUSINESS_RULES. Ejemplos del Operativo §2.2/§3.1; lo que no trae, de A07."""
    year = (today or date.today()).year
    return {
        "deposit_percentage": Decimal(30),  # Operativo §2.3, §3.1
        "second_payment_percentage": Decimal(40),  # Operativo §3.1
        "second_payment_days_before": 90,  # A07
        "final_payment_percentage": Decimal(30),  # A07 (30/40/30)
        "final_payment_days_before": 15,  # Operativo §3.1 "15 días antes del evento"
        "tentative_hold_hours": 48,  # DEC apartado tentativo
        "quote_validity_days": 7,  # Operativo §2.2 "ej. 7 días"
        "guest_tolerance_percentage": Decimal(5),  # Operativo §3.1 "+5%"
        "extra_guest_price": Decimal(1150),  # A07
        "volume_discount_tiers": [{"min_guests": 150, "discount_percentage": 5}, {"min_guests": 200, "discount_percentage": 8}],  # A07
        "volume_discount_categories": ["BANQUETE"],  # P-21 (A07 "cubierto de banquete")
        "holiday_surcharge_percentage": Decimal(20),  # A07
        "holiday_dates": [d.isoformat() for y in (year, year + 1) for d in official_holidays(y)],
        "tax_percentage": Decimal(16),  # P-11 (A06/A07)
        # Operativo §3.1: >90 días 80%; 30-90 días 50%; <30 días 0%
        "cancellation_policy_json": [
            {"min_days_before": 91, "refund_percentage": 80},
            {"min_days_before": 30, "refund_percentage": 50},
            {"min_days_before": 0, "refund_percentage": 0},
        ],
    }


def refund_percentage(policy: list[dict], days_before: int) -> Decimal:
    """Política de cancelación (Operativo §3.1): primer tramo cuyo mínimo de días se cumple."""
    for tier in sorted(policy, key=lambda t: t["min_days_before"], reverse=True):
        if days_before >= tier["min_days_before"]:
            return Decimal(str(tier["refund_percentage"]))
    return Decimal(0)


def volume_discount_percentage(tiers: list[dict], guests: int | None) -> Decimal:
    """Descuento por volumen de invitados (Operativo §2.2): el del tramo más alto alcanzado."""
    reached = [t for t in tiers if guests is not None and guests >= t["min_guests"]]
    return Decimal(str(max(reached, key=lambda t: t["min_guests"])["discount_percentage"])) if reached else Decimal(0)


@dataclass(frozen=True)
class Line:
    category: str
    quantity: Decimal
    unit_price: Decimal

    @property
    def total(self) -> Decimal:
        return money(Decimal(self.quantity) * Decimal(self.unit_price))


def calculate(lines: list[Line], rules, guests: int | None, event_date: date | None, coupon_percentage: Decimal | None = None) -> dict:
    """Cotización completa. `rules` es un BUSINESS_RULES (o cualquier objeto con sus atributos)."""
    subtotal = money(sum((l.total for l in lines), Decimal(0)))

    # Descuentos: no se acumulan; se aplica el mayor (P-13)
    vol_pct = volume_discount_percentage(rules.volume_discount_tiers, guests)
    vol_base = money(sum((l.total for l in lines if l.category in rules.volume_discount_categories), Decimal(0)))
    vol_amount = percent_of(vol_base, vol_pct)
    coupon_amount = percent_of(subtotal, coupon_percentage) if coupon_percentage else Decimal("0.00")
    if coupon_amount > vol_amount:
        discount, discount_source = coupon_amount, "COUPON"
    elif vol_amount > 0:
        discount, discount_source = vol_amount, "VOLUME"
    else:
        discount, discount_source = Decimal("0.00"), None

    # Recargo por fecha festiva sobre la renta del recinto (Operativo §2.2, A07)
    is_holiday = event_date is not None and event_date.isoformat() in rules.holiday_dates
    rent_base = money(sum((l.total for l in lines if l.category == "RENTA_RECINTO"), Decimal(0)))
    surcharge = percent_of(rent_base, rules.holiday_surcharge_percentage) if is_holiday else Decimal("0.00")

    taxable = subtotal - discount + surcharge
    tax = percent_of(taxable, rules.tax_percentage)
    total = taxable + tax

    # Esquema de pagos (Operativo §3.1); la liquidación absorbe el redondeo para que sume exacto
    deposit = percent_of(total, rules.deposit_percentage)
    second = percent_of(total, rules.second_payment_percentage)
    due = lambda days: (event_date - timedelta(days=days)) if event_date else None  # noqa: E731
    payments = [
        {"kind": "DEPOSIT", "percentage": Decimal(rules.deposit_percentage), "amount": deposit, "due_date": None},
        {"kind": "SECOND", "percentage": Decimal(rules.second_payment_percentage), "amount": second,
         "due_date": due(rules.second_payment_days_before)},
        {"kind": "FINAL", "percentage": Decimal(rules.final_payment_percentage), "amount": total - deposit - second,
         "due_date": due(rules.final_payment_days_before)},
    ]

    # Tolerancia de aforo (Operativo §3.1): invitados de cortesía sin costo
    tolerance_guests = int((Decimal(guests) * Decimal(rules.guest_tolerance_percentage) / 100).to_integral_value(ROUND_DOWN)) if guests else 0

    return {
        "subtotal": subtotal,
        "volume_discount": {"percentage": vol_pct, "base": vol_base, "amount": vol_amount},
        "coupon_discount": {"percentage": Decimal(coupon_percentage or 0), "amount": coupon_amount},
        "discount_amount": discount,
        "discount_source": discount_source,
        "holiday_surcharge": {"applies": is_holiday, "percentage": Decimal(rules.holiday_surcharge_percentage), "base": rent_base, "amount": surcharge},
        "tax": {"percentage": Decimal(rules.tax_percentage), "base": taxable, "amount": tax},
        "total": total,
        "payments": payments,
        "tolerance": {"percentage": Decimal(rules.guest_tolerance_percentage), "guests": tolerance_guests,
                      "extra_guest_price": money(rules.extra_guest_price)},
    }
