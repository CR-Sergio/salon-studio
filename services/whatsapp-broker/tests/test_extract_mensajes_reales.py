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


@pytest.mark.parametrize("text,when", [
    ("Boda el 20 de marzo de 10 a 3 de la tarde", "2027-03-20"), ("15 de mayo de 14:00 a 20:00", "2027-05-15"),
    ("el 13 de noviembre de 12 a 8 pm", "2027-11-13"), ("20 de marzo de 18 hrs", "2027-03-20"), ("mi cel 10-12-34-56-78", None)])
def test_una_hora_o_un_celular_no_es_un_anio(text, when):
    assert commercial.extract(text, TODAY).get("tentative_date") == when


@pytest.mark.parametrize("text,budget,guests", [
    ("Boda 20 de marzo 2027 $400,000 250 personas", 400_000, 250), ("presupuesto 400,000 250 personas", 400_000, 250),
    ("presupuesto 400000 250 personas", 400_000, 250), ("Presupuesto: 400,000 Invitados: 250", 400_000, 250),
    ("Tipo de evento: Boda\nFecha: 20/03/2027\nInvitados: 250\nPresupuesto: 400,000", 400_000, 250),
    ("Hola quiero un presupuesto para mi boda. Mi presupuesto es 400,000", 400_000, None),
    ("el presupuesto que tenemos contemplado es de 350,000", 350_000, None), ("presupuesto de 300,000 a 400,000", 400_000, None),
    ("unos 300 a 350 mil pesos", 350_000, None), ("250", None, 250), ("400,000", 400_000, None), ("400000", 400_000, None),
    ("somos 250", None, 250), ("aprox 200", None, 200), ("ya deposité 20 mil pesos del anticipo", None, None),
    ("otro salón me cobra 80 mil", None, None), ("1500 pesos por persona", None, None)])
def test_dinero_e_invitados_juntos(text, budget, guests):
    got = commercial.extract(text, TODAY)
    assert (got.get("budget"), got.get("guest_count")) == (budget, guests)


@pytest.mark.parametrize("text", ["ya deposité 20 mil pesos", "ya pagué $20,000", "¿y si gasto 80 mil?", "mi hermano pagó 90 mil", "250", "400,000"])
def test_lo_que_ya_se_sabe_no_cambia_por_una_cifra_suelta(text):
    assert commercial.extract(text, TODAY, wants=()) == {}
    assert commercial.extract("mi presupuesto ahora es 500 mil, somos 180 personas", TODAY, wants=()) == {"budget": 500_000, "guest_count": 180}
