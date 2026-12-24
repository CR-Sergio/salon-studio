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


# Días de descanso obligatorio (Ley Federal del Trabajo, art. 74) + 31 de diciembre ("fin de año", A07)
LEGAL_HOLIDAYS = {
    "ANIO_NUEVO": "Año Nuevo",
    "CONSTITUCION": "Día de la Constitución",
    "BENITO_JUAREZ": "Natalicio de Benito Juárez",
    "TRABAJO": "Día del Trabajo",
    "INDEPENDENCIA": "Día de la Independencia",
    "TRANSMISION_PODER": "Transmisión del Poder Ejecutivo Federal",
    "REVOLUCION": "Día de la Revolución",
    "NAVIDAD": "Navidad",
    "FIN_DE_ANIO": "Fin de año",
}


def legal_holidays(year: int) -> dict[str, date]:
    """Festivos de ley del año, calculados al vuelo (DEC 05/11/2026): sirven para cualquier año."""
    days = {
        "ANIO_NUEVO": date(year, 1, 1), "CONSTITUCION": _nth_monday(year, 2, 1), "BENITO_JUAREZ": _nth_monday(year, 3, 3),
        "TRABAJO": date(year, 5, 1), "INDEPENDENCIA": date(year, 9, 16), "REVOLUCION": _nth_monday(year, 11, 3),
        "NAVIDAD": date(year, 12, 25), "FIN_DE_ANIO": date(year, 12, 31),
    }
    if year >= 2024 and (year - 2024) % 6 == 0:  # cada 6 años desde 2024
        days["TRANSMISION_PODER"] = date(year, 10, 1)
    return days


def official_holidays(year: int) -> list[date]:
    return sorted(legal_holidays(year).values())


def holidays_for(year: int, rules) -> dict[date, str]:
    """Festivos del salón en un año: los de ley (menos los que excluyó) + sus fechas propias.

    `custom_holidays`: "MM-DD" se repite cada año; "AAAA-MM-DD" es de una sola vez.
    """
    result = {d: LEGAL_HOLIDAYS[k] for k, d in legal_holidays(year).items() if k not in rules.excluded_legal_holidays}
    for value in rules.custom_holidays:
        if len(value) == 5:  # MM-DD
            try:
                result[date(year, int(value[:2]), int(value[3:]))] = "Fecha del salón (cada año)"
            except ValueError:  # 29 de febrero en año no bisiesto
                pass
        elif date.fromisoformat(value).year == year:
            result[date.fromisoformat(value)] = "Fecha del salón"
    return result


def default_rules() -> dict:
    """Valores iniciales de BUSINESS_RULES. Ejemplos del Operativo §2.2/§3.1; lo que no trae, de A07."""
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
        "volume_discount_categories": ["BANQUETE", "BEBIDAS"],  # P-21: lo que se cobra por persona
        "holiday_surcharge_percentage": Decimal(20),  # A07
        "custom_holidays": [],  # DEC: fechas propias del salón (MM-DD o AAAA-MM-DD)
        "excluded_legal_holidays": [],  # DEC: festivos de ley que no le aplican
        "tax_percentage": Decimal(16),  # P-11 (A06/A07)
        "max_party_size": 20,  # Q18
        "warn_over_capacity": True,  # Q23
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


def calculate(lines: list[Line], rules, guests: int | None, event_date: date | None, coupon_percentage: Decimal | None = None,
              *, today: date) -> dict:
    """Cotización completa. `rules` es un BUSINESS_RULES (o cualquier objeto con sus atributos); `today` es el hoy del tenant."""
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
    holiday_name = holidays_for(event_date.year, rules).get(event_date) if event_date else None
    is_holiday = holiday_name is not None
    rent_base = money(sum((l.total for l in lines if l.category == "RENTA_RECINTO"), Decimal(0)))
    surcharge = percent_of(rent_base, rules.holiday_surcharge_percentage) if is_holiday else Decimal("0.00")

    taxable = subtotal - discount + surcharge
    tax = percent_of(taxable, rules.tax_percentage)
    total = taxable + tax

    # Esquema de pagos (Operativo §3.1); la liquidación absorbe el redondeo para que sume exacto
    deposit = percent_of(total, rules.deposit_percentage)
    second = percent_of(total, rules.second_payment_percentage)
    def due(days: int) -> tuple[date | None, bool]:
        """DEC: si el plazo ya pasó al cotizar (evento muy próximo), vence al aceptar y se marca (ver `due_on_acceptance`)."""
        if event_date is None:
            return None, False
        raw = event_date - timedelta(days=days)
        return (today, True) if raw < today else (raw, False)

    second_due, second_adjusted = due(rules.second_payment_days_before)
    final_due, final_adjusted = due(rules.final_payment_days_before)
    payments = [
        {"kind": "DEPOSIT", "percentage": Decimal(rules.deposit_percentage), "amount": deposit, "due_date": None, "due_adjusted": False, "due_label": ACCEPT_LABEL},
        {"kind": "SECOND", "percentage": Decimal(rules.second_payment_percentage), "amount": second,
         "due_date": second_due, "due_adjusted": second_adjusted, "due_label": _label(second_adjusted)},
        {"kind": "FINAL", "percentage": Decimal(rules.final_payment_percentage), "amount": total - deposit - second,
         "due_date": final_due, "due_adjusted": final_adjusted, "due_label": _label(final_adjusted)},
    ]

    # Tolerancia de aforo (Operativo §3.1): invitados de cortesía sin costo
    tolerance_guests = int((Decimal(guests) * Decimal(rules.guest_tolerance_percentage) / 100).to_integral_value(ROUND_DOWN)) if guests else 0

    return {
        "subtotal": subtotal,
        "volume_discount": {"percentage": vol_pct, "base": vol_base, "amount": vol_amount},
        "coupon_discount": {"percentage": Decimal(coupon_percentage or 0), "amount": coupon_amount},
        "discount_amount": discount,
        "discount_source": discount_source,
        "holiday_surcharge": {"applies": is_holiday, "name": holiday_name, "percentage": Decimal(rules.holiday_surcharge_percentage),
                              "base": rent_base, "amount": surcharge},
        "tax": {"percentage": Decimal(rules.tax_percentage), "base": taxable, "amount": tax},
        "total": total,
        "payments": payments,
        "tolerance": {"percentage": Decimal(rules.guest_tolerance_percentage), "guests": tolerance_guests,
                      "extra_guest_price": money(rules.extra_guest_price)},
    }


ACCEPT_LABEL = "Vence al aceptar la propuesta"


def _label(adjusted: bool) -> str | None:
    return ACCEPT_LABEL if adjusted else None


def due_on_acceptance(payments: list[dict], accepted_on: date) -> list[dict]:
    """Sprint 10b: ningún hito vence antes de la aceptación; el que ya pasó vence ese día y lo dice la etiqueta."""
    out = []
    for p in payments:
        d = p.get("due_date")
        if d is not None and str(d) < accepted_on.isoformat():
            p = {**p, "due_date": accepted_on.isoformat(), "due_adjusted": True, "due_label": ACCEPT_LABEL}
        out.append(p)
    return out
