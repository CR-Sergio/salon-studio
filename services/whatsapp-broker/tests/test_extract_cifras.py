from datetime import date

import pytest

from app import commercial

TODAY = date(2026, 12, 21)


@pytest.mark.parametrize(
    "text,budget",
    [
        ("presupuesto de 1.5 millones", 1_500_000),
        ("presupuesto 2 millones", 2_000_000),
        ("presupuesto 900 mil", 900_000),
        ("presupuesto 400k", 400_000),
        ("presupuesto $250,000", 250_000),
    ],
)
def test_presupuesto_con_mil_y_millones(text, budget):
    # Operativo §2.1 C01; SRS §4 LEADS.budget
    assert commercial.extract(text, TODAY)["budget"] == budget


@pytest.mark.parametrize(
    "text,guests",
    [
        ("boda para 1,200 personas", 1200),
        ("somos 300 personas", 300),
        ("unos 250", 250),
    ],
)
def test_invitados_con_separador_de_miles(text, guests):
    # Operativo §2.1 C01; SRS §4 LEADS.guest_count
    assert commercial.extract(text, TODAY)["guest_count"] == guests
