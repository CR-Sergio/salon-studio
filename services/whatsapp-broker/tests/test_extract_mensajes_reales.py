"""C01 · formas comunes de decir presupuesto, fecha e invitados; lo dudoso no se adivina (Operativo §2.1, SRS §4 LEADS)."""
import random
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


@pytest.mark.parametrize("text,want", [
    ("boda el 1 de octubre de 2027 para 200 personas: 400 mil", {"guest_count": 200, "budget": 400_000, "tentative_date": "2027-10-01"}),
    ("Boda - 15 de octubre de 2027 - Invitados: 250 - 400 mil", {"guest_count": 250, "budget": 400_000, "tentative_date": "2027-10-15"}),
    ("250 personas: 50 niños y 200 adultos", {"guest_count": 250}), ("boda de 200 personas: 20 mesas", {"guest_count": 200}),
    ("XV el 20 de marzo de 30 personas, presupuesto 100 mil", {"guest_count": 30, "budget": 100_000, "tentative_date": "2027-03-20"}),
    ("Aniversario el 5 de junio de 25 personas", {"guest_count": 25, "tentative_date": "2027-06-05", "event_type": "ANIVERSARIO"}),
    ("Invitados: 200 a 380", {"guest_count": 380}), ("Invitados: 200-250", {"guest_count": 250}), ("entre 200 y 250 personas", {"guest_count": 250}),
    ("Boda para 10 mil personas", {"guest_count": None}), ("evento de 2 mil personas", {"guest_count": 2000}),
    ("presupuesto de 800 pesos por persona", {"budget": None}), ("puedo dar 50 mil de enganche", {"budget": None}),
    ("les adelanto 10 mil pesos", {"budget": None}), ("en otro salón me cotizaron 300 mil", {"budget": None}), ("20 mil dólares", {"budget": None}),
    ("¿cuesta $800 por invitado?", {"budget": None}), ("aniversario de bodas", {"event_type": "ANIVERSARIO"}),
    ("ya no puedo el 9 de julio, mejor el 16 de julio", {"tentative_date": "2027-07-16"}),
    ("mejor el 9 de julio, el 16 de julio ya no puedo", {"tentative_date": "2027-07-09"}),
    ("el 16 de julio en vez del 9 de julio", {"tentative_date": "2027-07-16"}),
    ("no van a ser 200 invitados sino 150 invitados", {"guest_count": 150}), ("mi presupuesto ya no es 400 mil, es 500 mil", {"budget": 500_000}),
    ("quiero ver el salón para una boda el 20 de marzo", {"tentative_date": "2027-03-20"}),
    ("¿Puedo ir a ver el salón el 10 de enero?", {"tentative_date": None}), ("¿El anticipo se paga antes del 15 de enero?", {"tentative_date": None})])
def test_lista_de_la_tercera_vuelta(text, want):
    got = commercial.extract(text, TODAY)
    assert {k: got.get(k) for k in want} == want


@pytest.mark.parametrize("text,guests", [("¿Las mesas son de 10 personas?", None), ("llegamos unos 20 minutos tarde", None), ("20 personas más", None),
                                         ("¿caben 300 personas?", None), ("¿y si somos 300 personas?", 300), ("mejor somos 180 personas", 180)])
def test_una_pregunta_no_cambia_los_invitados_que_ya_se_saben(text, guests):
    assert commercial.extract(text, TODAY, wants=()).get("guest_count") == guests


def test_corregir_el_tipo_de_evento():
    assert commercial.extract("no es boda, es aniversario", TODAY) == {"event_type": "ANIVERSARIO", "corrects_type": True}
    assert commercial.extract("perdón, son XV años", TODAY) == {"event_type": "XV_ANOS", "corrects_type": True}
    assert "corrects_type" not in commercial.extract("Boda para 200 personas", TODAY)


@pytest.mark.parametrize("wants", [("invitados", "presupuesto"), ()])
@pytest.mark.parametrize("text,guests", [("para 250 personas más o menos", 250), ("250 personas más o menos", 250), ("unos 250 más o menos", 250),
                                         ("son 150 personas más 20 niños", 150), ("20 personas más", None), ("unos 20 más.", None)])
def test_mas_o_menos_no_es_agregar_gente(text, guests, wants):
    assert commercial.extract(text, TODAY, wants=wants).get("guest_count") == guests


def test_somos_250_mas_o_menos():
    assert commercial.extract("Somos 250 más o menos", TODAY)["guest_count"] == 250
    assert commercial.extract("250 más o menos", TODAY)["guest_count"] == 250


@pytest.mark.parametrize("text,guests", [
    ("entre 200 y 250", 250), ("Entre 200 y 250.", 250), ("entre 2000 y 2500", 2500), ("200 a 250", 250), ("200-250", 250), ("de 200 a 250", 250),
    ("unos 200 a 250", 250), ("entre 200 y 250 más o menos", 250), ("250 personas más/menos", 250), ("unos 250 más/menos", 250), ("250 más/menos", 250),
    ("en lugar de 200 somos 250", 250), ("unos 250 mínimo", 250), ("unos 250 y 20 niños", 250),
    ("entre 80 y 100", 100), ("Invitados: entre 1,000 y 1,200", 1200), ("Necesito 8 mesas para 80 personas", 80), ("mesa de dulces para 90 invitados", 90), ("Invitados: 1,000 a 1,200", 1200), ("somos entre 200 y 250", 250), ("unos 250 - $400,000", 250), ("somos entre 200 y 250 mil", None), ("de 10 a 12", None), ("10-12", None), ("1500$", None), ("100%", None), ("llegamos en unos 20 min", None), ("entre 200 y 250 mil", None), ("unos 200 a 250 mil", None)])
def test_respuestas_cortas_al_numero_de_invitados(text, guests):
    assert commercial.extract(text, TODAY).get("guest_count") == guests


@pytest.mark.parametrize("text", ["- Boda\n- unos 250\n- 18:00 a 23:00\n- presupuesto 400 mil", "boda - unos 250 - 18:00 hrs - presupuesto 400 mil", "unos 250 - 20/03",
                                  "- unos 250\n- 12 pm", "- unos 250\n- 55 1234 5678", "- unos 250\n- 2027", "unos 250 a 18:00", "somos 250 - 1800 hrs", "unos 250\n500 pesos"])
def test_lo_que_sigue_a_los_invitados_no_es_un_rango(text):
    assert commercial.extract(text, TODAY)["guest_count"] == 250


@pytest.mark.parametrize("text", ["2026-2027", "2027 o 2028", "1800 a 2300", "10 a 12"])
def test_anios_y_horas_no_son_un_rango_de_invitados(text):
    assert "guest_count" not in commercial.extract(text, TODAY)


@pytest.mark.parametrize("text", [
    "boda el 20 de marzo de 2027, de 5 a 11, invitados: 180, presupuesto 400 mil", "boda, horario de 14 a 22, invitados: 180", "a las 18, invitados: 180", "a las 18 invitados: 180",
    "Invitados: 180 - 844 123 4567\nPresupuesto 400 mil", "invitados: 180 / 350 pesos por persona", "Invitados: 180 - 1800 hrs", "Invitados: 180 - 350 pesos", "Invitados: 180 a 18:00",
    "18 mesas, 180 personas", "18 mesas\n180 personas", "18 mesas y 180 personas", "unos 180 o 500 el platillo", "unos 180 a 600 cada platillo", "unos 180 a 844 123 4567",
    "unos 180 a 800 por persona"])
def test_lo_que_rodea_a_los_invitados_no_los_cambia(text):
    assert commercial.extract(text, TODAY)["guest_count"] == 180
    assert commercial.extract(text, TODAY, wants=()).get("guest_count") == 180


@pytest.mark.parametrize("seed", range(4))
def test_mensajes_completos_en_cualquier_orden(seed):
    rnd = random.Random(seed)
    guests = ["Invitados: 180", "invitados: 180", "180 personas", "180 invitados", "unos 180", "unos 150 a 180", "Invitados: 150 a 180", "entre 150 y 180 personas", "180 personas más o menos",
              "Invitados: entre 150 y 180", "Número de invitados: entre 150 y 180", "Personas: unos 180"]
    others = ["Boda", "20 de marzo de 2027", "20/03/2027", "de 5 a 11", "18:00 a 23:00", "a las 18", "18 hrs", "7 pm", "844 123 4567", "tel 55 1234 5678", "presupuesto 400 mil", "$400,000",
              "350 pesos por persona", "18 mesas", "10 meseros", "20 minutos de show", "gracias"]
    for _ in range(500):
        parts = [rnd.choice(guests), *rnd.sample(others, rnd.randint(1, 5))]
        rnd.shuffle(parts)
        text = rnd.choice([", ", "\n", "\n- ", " - ", ". ", "; ", " / "]).join(parts)
        assert commercial.extract(text, TODAY).get("guest_count") == 180, text
