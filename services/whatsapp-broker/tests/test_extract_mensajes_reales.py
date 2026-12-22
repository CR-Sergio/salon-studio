"""C01 · formas comunes de decir presupuesto, fecha e invitados; lo dudoso no se adivina (Operativo §2.1, SRS §4 LEADS)."""
from datetime import date

import pytest

from app import commercial

TODAY = date(2026, 12, 21)


@pytest.mark.parametrize("text,budget", [
    ("presupuesto $1'200,000", 1_200_000), ("presupuesto $1’200,000", 1_200_000),
    ("presupuesto 400 000", 400_000), ("presupuesto 1 200 000", 1_200_000),
    ("presupuesto 1 millón 200 mil", 1_200_000), ("presupuesto un millón", 1_000_000), ("1 millón y medio", 1_500_000),
    ("medio millón", 500_000), ("400 mil", 400_000), ("400mil", 400_000), ("unos 400 mil pesos", 400_000), ("como 400 mil", 400_000),
    ("350,000 pesos", 350_000), ("400 mil de presupuesto para 250 personas", 400_000), ("400000 de presupuesto", 400_000),
    ("presupuesto entre 300 y 400 mil", 400_000), ("presupuesto de 300 a 400 mil", 400_000), ("entre $300,000 y $400,000", 400_000),
    ("Boda el 20 de marzo de 2027, unos 250, presupuesto 400 mil", 400_000),
])
def test_presupuesto(text, budget):
    assert commercial.extract(text, TODAY).get("budget") == budget


@pytest.mark.parametrize("text", [
    "quiero un presupuesto para una boda el 20 de marzo de 2027 para 200 personas", "presupuesto para 150 personas",
    "presupuesto para el 20/03/2027", "presupuesto para marzo 2027", "presupuesto 400", "presupuesto 50,000 mil",
    "¿el anticipo es de 20 mil?", "somos 250", "mi teléfono es 81 1234 5678", "2 mil invitados"])
def test_no_inventa_un_presupuesto(text):
    assert "budget" not in commercial.extract(text, TODAY)


@pytest.mark.parametrize("text,guests", [
    ("unos 400 mil pesos", None), ("como 400 mil", None), ("Evento corporativo para 200 ejecutivos", 200), ("unas 180 personas", 180),
    ("entre 200 y 250 personas", 250), ("400 mil de presupuesto para 250 personas", 250), ("unos 250", 250)])
def test_invitados(text, guests):
    assert commercial.extract(text, TODAY).get("guest_count") == guests


@pytest.mark.parametrize("text,when", [
    ("27/03/27", "2027-03-27"), ("27-03-2027", "2027-03-27"), ("27 marzo 2027", "2027-03-27"), ("1o de mayo", "2027-05-01"),
    ("primero de mayo", "2027-05-01"), ("20 de marzo de 28", "2028-03-20"), ("20 de marzo", "2027-03-20"),
    ("20 de marzo 80 personas", "2027-03-20"), ("20 de marzo 200 personas", "2027-03-20"), ("31/02/2027", None)])
def test_fecha(text, when):
    assert commercial.extract(text, TODAY).get("tentative_date") == when


@pytest.mark.parametrize("text,asks", [("Evento para 200 ejecutivos", False), ("quiero un ejecutivo", True), ("pásame con un ejecutivo", True)])
def test_ejecutivos_invitados_no_es_pedir_asesor(text, asks):
    assert bool(commercial.ASESOR.search(text)) is asks
