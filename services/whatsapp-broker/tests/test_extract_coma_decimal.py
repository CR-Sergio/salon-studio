"""C01 · presupuesto con coma decimal o centavos (issue #55; Operativo §2.1, SRS §4 LEADS.budget)."""
from datetime import date

import pytest

from app import commercial

TODAY = date(2026, 12, 21)


@pytest.mark.parametrize("text,budget", [
    ("presupuesto 1,5 millones", 1_500_000),
    ("presupuesto 120.000,00", 120_000),
    ("presupuesto 1.200.000,50", 1_200_000),
    ("presupuesto 120,000.00", 120_000),
    ("presupuesto 250000.00", 250_000),
    ("presupuesto de 1,500 mil", 1_500_000),
    ("presupuesto de 1.500 mil", 1_500_000),
    ("presupuesto 2,25 millones.", 2_250_000),
    ("tengo $1.5 millones", 1_500_000),
    ("presupuesto 400,000, somos 200 personas", 400_000),
])
def test_presupuesto_con_coma_decimal_o_centavos(text, budget):
    assert commercial.extract(text, TODAY)["budget"] == budget


@pytest.mark.parametrize("text", ["presupuesto 1,5", "presupuesto 12,34,5", "presupuesto 1.20.000", "presupuesto 1,200.000,00"])
def test_una_cifra_que_no_se_entiende_no_se_adivina(text):
    assert "budget" not in commercial.extract(text, TODAY)
