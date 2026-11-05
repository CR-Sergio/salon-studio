"""Motor de reglas (pruebas unitarias, sin base) con los ejemplos del Operativo §2.2/§3.1 y de A06/A07."""
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from app.pricing import Line, calculate, default_rules, official_holidays, refund_percentage, volume_discount_percentage

RULES = SimpleNamespace(**default_rules(date(2026, 11, 5)))
EVENT = date(2027, 3, 20)


def test_cancelacion_por_tramos_del_operativo():
    """Operativo §3.1: >90 días 80%; 30-90 días 50%; <30 días 0%."""
    policy = RULES.cancellation_policy_json
    assert [refund_percentage(policy, d) for d in (200, 91, 90, 30, 29, 0)] == [80, 80, 50, 50, 0, 0]


def test_descuento_por_volumen_por_tramos():
    tiers = RULES.volume_discount_tiers  # A07: 150-199 −5%, 200+ −8%
    assert [volume_discount_percentage(tiers, g) for g in (None, 0, 149, 150, 199, 200, 500)] == [0, 0, 0, 5, 5, 8, 8]


def test_dias_festivos_de_ley():
    assert official_holidays(2027) == [date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 15), date(2027, 5, 1),
                                       date(2027, 9, 16), date(2027, 11, 15), date(2027, 12, 25), date(2027, 12, 31)]
    assert date(2030, 10, 1) in official_holidays(2030)


def _a06_lines():
    # Conceptos del mockup A06 (suma $428,500)
    return [
        Line("RENTA_RECINTO", D(1), D(120000)),
        Line("BANQUETE", D(220), D(650)),
        Line("BEBIDAS", D(220), D(250)),
        Line("SILLERIA_MOBILIARIO", D(220), D(185)),
        Line("MANTELERIA_TEXTILES", D(22), D(490)),
        Line("DISENO_FLORAL", D(22), D(1150)),
        Line("LOGISTICA_PERSONAL", D(1), D(18000)),
        Line("LOGISTICA_PERSONAL", D(1), D(15720)),
    ]


def test_cotizacion_tipo_a06_con_reglas_por_defecto():
    q = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT)
    assert q["subtotal"] == D("428500.00")
    # volumen 8% (220 invitados) sobre banquete (P-21): 143,000 × 8% = 11,440
    assert q["volume_discount"] == {"percentage": 8, "base": D("143000.00"), "amount": D("11440.00")}
    assert (q["discount_amount"], q["discount_source"]) == (D("11440.00"), "VOLUME")
    assert q["holiday_surcharge"]["applies"] is False
    assert q["tax"]["base"] == D("417060.00") and q["tax"]["amount"] == D("66729.60")  # IVA 16%
    assert q["total"] == D("483789.60")
    # Operativo §3.1: 30/40/30; anticipo al firmar, 2.º pago 90 días antes, liquidación 15 días antes
    assert [p["amount"] for p in q["payments"]] == [D("145136.88"), D("193515.84"), D("145136.88")]
    assert sum(p["amount"] for p in q["payments"]) == q["total"]
    assert [p["due_date"] for p in q["payments"]] == [None, date(2026, 12, 20), date(2027, 3, 5)]
    # tolerancia +5% de 220 = 11 invitados (A06)
    assert q["tolerance"]["guests"] == 11 and q["tolerance"]["extra_guest_price"] == D("1150.00")


def test_categorias_de_volumen_configurables_como_a06():
    """A06 aplica el 8% a renta + banquete + barra: −$25,440 (P-21)."""
    rules = SimpleNamespace(**{**vars(RULES), "volume_discount_categories": ["RENTA_RECINTO", "BANQUETE", "BEBIDAS"]})
    assert calculate(_a06_lines(), rules, guests=220, event_date=EVENT)["discount_amount"] == D("25440.00")


def test_cupon_y_volumen_no_se_acumulan_gana_el_mayor():
    """P-13."""
    small = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, coupon_percentage=D(2))  # 2% de 428,500 = 8,570 < 11,440
    assert (small["discount_amount"], small["discount_source"]) == (D("11440.00"), "VOLUME")
    big = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, coupon_percentage=D(10))  # 42,850 > 11,440
    assert (big["discount_amount"], big["discount_source"]) == (D("42850.00"), "COUPON")


def test_recargo_festivo_solo_sobre_la_renta():
    holiday = date(2027, 12, 31)
    q = calculate(_a06_lines(), RULES, guests=220, event_date=holiday)
    assert q["holiday_surcharge"] == {"applies": True, "percentage": 20, "base": D("120000.00"), "amount": D("24000.00")}
    assert q["tax"]["base"] == D("428500.00") - D("11440.00") + D("24000.00")


def test_casos_limite():
    empty = calculate([], RULES, guests=None, event_date=None)
    assert (empty["subtotal"], empty["total"], empty["discount_source"]) == (0, 0, None)
    assert [p["due_date"] for p in empty["payments"]] == [None, None, None]
    zero = calculate([Line("BANQUETE", D(0), D(650))], RULES, guests=0, event_date=EVENT)
    assert zero["total"] == 0 and zero["tolerance"]["guests"] == 0
    # redondeo a centavos, mitad hacia arriba
    odd = calculate([Line("BANQUETE", D("3"), D("33.335"))], SimpleNamespace(**{**vars(RULES), "tax_percentage": D(0)}), guests=10, event_date=None)
    assert odd["subtotal"] == D("100.01")
