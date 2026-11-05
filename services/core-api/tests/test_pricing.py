"""Motor de reglas (pruebas unitarias, sin base) con los ejemplos del Operativo §2.2/§3.1 y de A06/A07."""
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from app.pricing import Line, calculate, default_rules, holidays_for, official_holidays, refund_percentage, volume_discount_percentage

RULES = SimpleNamespace(**default_rules())
EVENT = date(2027, 3, 20)
TODAY = date(2026, 11, 5)  # fecha fija para que las pruebas no dependan del día en que corren


def rules(**changes):
    return SimpleNamespace(**{**vars(RULES), **changes})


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
    q = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, today=TODAY)
    assert q["subtotal"] == D("428500.00")
    # P-21 resuelto: volumen 8% (220 invitados) sobre banquete + bebidas: 198,000 × 8% = 15,840
    assert q["volume_discount"] == {"percentage": 8, "base": D("198000.00"), "amount": D("15840.00")}
    assert (q["discount_amount"], q["discount_source"]) == (D("15840.00"), "VOLUME")
    assert q["holiday_surcharge"]["applies"] is False
    assert q["tax"]["base"] == D("412660.00") and q["tax"]["amount"] == D("66025.60")  # IVA 16%
    assert q["total"] == D("478685.60")
    # Operativo §3.1: 30/40/30; anticipo al firmar, 2.º pago 90 días antes, liquidación 15 días antes
    assert [p["amount"] for p in q["payments"]] == [D("143605.68"), D("191474.24"), D("143605.68")]
    assert sum(p["amount"] for p in q["payments"]) == q["total"]
    assert [p["due_date"] for p in q["payments"]] == [None, date(2026, 12, 20), date(2027, 3, 5)]
    assert [p["due_adjusted"] for p in q["payments"]] == [False, False, False]
    # tolerancia +5% de 220 = 11 invitados (A06)
    assert q["tolerance"]["guests"] == 11 and q["tolerance"]["extra_guest_price"] == D("1150.00")


def test_categorias_de_volumen_configurables_como_a06():
    """A06 aplica el 8% a renta + banquete + barra: −$25,440 (P-21)."""
    a06 = rules(volume_discount_categories=["RENTA_RECINTO", "BANQUETE", "BEBIDAS"])
    assert calculate(_a06_lines(), a06, guests=220, event_date=EVENT, today=TODAY)["discount_amount"] == D("25440.00")
    solo_banquete = rules(volume_discount_categories=["BANQUETE"])  # criterio de A07
    assert calculate(_a06_lines(), solo_banquete, guests=220, event_date=EVENT, today=TODAY)["discount_amount"] == D("11440.00")


def test_cupon_y_volumen_no_se_acumulan_gana_el_mayor():
    """P-13."""
    small = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, coupon_percentage=D(2), today=TODAY)  # 2% de 428,500 = 8,570 < 15,840
    assert (small["discount_amount"], small["discount_source"]) == (D("15840.00"), "VOLUME")
    big = calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, coupon_percentage=D(10), today=TODAY)  # 42,850 > 15,840
    assert (big["discount_amount"], big["discount_source"]) == (D("42850.00"), "COUPON")


def test_recargo_festivo_solo_sobre_la_renta():
    holiday = date(2027, 12, 31)
    q = calculate(_a06_lines(), RULES, guests=220, event_date=holiday, today=TODAY)
    assert q["holiday_surcharge"] == {"applies": True, "name": "Fin de año", "percentage": 20, "base": D("120000.00"), "amount": D("24000.00")}
    assert q["tax"]["base"] == D("428500.00") - D("15840.00") + D("24000.00")


def test_casos_limite():
    empty = calculate([], RULES, guests=None, event_date=None, today=TODAY)
    assert (empty["subtotal"], empty["total"], empty["discount_source"]) == (0, 0, None)
    assert [p["due_date"] for p in empty["payments"]] == [None, None, None]
    zero = calculate([Line("BANQUETE", D(0), D(650))], RULES, guests=0, event_date=EVENT, today=TODAY)
    assert zero["total"] == 0 and zero["tolerance"]["guests"] == 0
    # redondeo a centavos, mitad hacia arriba
    odd = calculate([Line("BANQUETE", D("3"), D("33.335"))], SimpleNamespace(**{**vars(RULES), "tax_percentage": D(0)}), guests=10, event_date=None, today=TODAY)
    assert odd["subtotal"] == D("100.01")


def _surcharge(event_date, r=RULES):
    return calculate(_a06_lines(), r, guests=220, event_date=event_date, today=TODAY)["holiday_surcharge"]["amount"]


def test_festivos_de_ley_se_calculan_para_cualquier_anio():
    """DEC 05/11/2026: antes la lista fija solo cubría 2026-2027 y fallaba en 2028+."""
    assert official_holidays(2028) == [date(2028, 1, 1), date(2028, 2, 7), date(2028, 3, 20), date(2028, 5, 1),
                                       date(2028, 9, 16), date(2028, 11, 20), date(2028, 12, 25), date(2028, 12, 31)]
    assert official_holidays(2029) == [date(2029, 1, 1), date(2029, 2, 5), date(2029, 3, 19), date(2029, 5, 1),
                                       date(2029, 9, 16), date(2029, 11, 19), date(2029, 12, 25), date(2029, 12, 31)]
    assert _surcharge(date(2028, 2, 7)) == D("24000.00")  # 1er lunes de febrero de 2028
    assert _surcharge(date(2029, 11, 19)) == D("24000.00")  # 3er lunes de noviembre de 2029
    assert _surcharge(date(2029, 11, 20)) == 0


def test_fechas_propias_del_salon_y_exclusiones():
    r = rules(custom_holidays=["02-14", "2028-06-10", "02-29"], excluded_legal_holidays=["FIN_DE_ANIO"])
    assert _surcharge(date(2028, 2, 14), r) == _surcharge(date(2029, 2, 14), r) == D("24000.00")  # cada año
    assert _surcharge(date(2028, 6, 10), r) == D("24000.00")  # una sola vez
    assert _surcharge(date(2029, 6, 10), r) == 0
    assert _surcharge(date(2028, 2, 29), r) == D("24000.00")  # 29/02 solo en bisiesto…
    assert date(2029, 3, 1) not in holidays_for(2029, r)  # …y en 2029 no se mueve a otra fecha
    assert _surcharge(date(2028, 12, 31), r) == 0  # festivo de ley excluido por el salón
    assert _surcharge(date(2028, 12, 25), r) == D("24000.00")


def test_pagos_con_plazo_vencido_vencen_hoy():
    """DEC 05/11/2026: evento muy próximo → el 2.º pago o la liquidación vencen hoy y se marcan."""
    def payments(today):
        return calculate(_a06_lines(), RULES, guests=220, event_date=EVENT, today=today)["payments"]

    # a 78 días del evento: el 2.º pago (90 días antes) ya pasó; la liquidación (15 días antes) no
    p = payments(date(2027, 1, 1))
    assert [(x["due_date"], x["due_adjusted"]) for x in p[1:]] == [(date(2027, 1, 1), True), (date(2027, 3, 5), False)]
    # a 10 días del evento: los dos vencen hoy
    p = payments(date(2027, 3, 10))
    assert [(x["due_date"], x["due_adjusted"]) for x in p[1:]] == [(date(2027, 3, 10), True), (date(2027, 3, 10), True)]
    # justo en la fecha límite no se ajusta
    assert payments(date(2026, 12, 20))[1] == {**payments(date(2026, 12, 20))[1], "due_date": date(2026, 12, 20), "due_adjusted": False}
