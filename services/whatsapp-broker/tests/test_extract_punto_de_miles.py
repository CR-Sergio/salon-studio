from datetime import date

import pytest

from app import commercial

TODAY = date(2026, 12, 21)


@pytest.mark.parametrize(
    "text,budget",
    [
        ("presupuesto de 400.000", 400_000),
        ("presupuesto 1.200.000", 1_200_000),
        ("presupuesto de $1.200.000", 1_200_000),
        ("presupuesto 1.200", 1_200),
        ("presupuesto 1.5 millones", 1_500_000),
        ("presupuesto 400,000", 400_000),
    ],
)
def test_presupuesto_con_punto_de_miles(text, budget):
    # Operativo §2.1 C01; SRS §4 LEADS.budget
    assert commercial.extract(text, TODAY)["budget"] == budget


@pytest.mark.parametrize("text,guests", [("boda para 1.200 invitados", 1200), ("1.200 personas", 1200), ("boda para 1,200 invitados", 1200)])
def test_invitados_con_punto_de_miles(text, guests):
    # Operativo §2.1 C01; SRS §4 LEADS.guest_count
    assert commercial.extract(text, TODAY)["guest_count"] == guests
