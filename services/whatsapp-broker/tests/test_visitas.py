"""Op §2.1 · el bot agenda la visita que pide el cliente (#85)."""
from datetime import date

import pytest

from app import commercial, tools
from tests.test_bot_fecha_y_cupo import lead, turn  # noqa: F401

MONDAY = date(2026, 12, 21)
KNOWN = {"greeted": True, "asked": True, "checked": "2027-03-20"}


@pytest.fixture
def booked(lead, monkeypatch):  # noqa: F811
    calls = []

    def book(tenant_id, lead_id, when, location_id=None):
        calls.append(when)
        return None if when < "2026-12-21" else {"when": when, "rescheduled": len(calls) > 1}

    monkeypatch.setattr(tools, "book_appointment", book)
    return calls


def turn_and_yes(text, state):
    """Si el bot propone el día y la hora, el cliente contesta que sí."""
    out, state, handoff = turn(text, state)
    return turn("sí", state) if "Contesta «sí»" in out.text else (out, state, handoff)


@pytest.mark.parametrize("text,when", [
    ("quiero agendar una cita el 10 de enero a las 5 pm", "2027-01-10T17:00"), ("¿puedo visitar el salón mañana a las 11?", "2026-12-22T11:00"),
    ("me gustaría conocer el lugar el sábado a las 10:30 am", "2026-12-26T10:30"), ("quiero ir a ver el salón el 10/01/2027 a las 17:30", "2027-01-10T17:30"),
    ("una visita pasado mañana a mediodía", "2026-12-23T12:00"), ("cita el lunes a las 4 de la tarde", "2026-12-28T16:00")])
def test_agenda_la_visita_con_dia_y_hora(booked, lead, text, when):  # noqa: F811
    out, state, handoff = turn(text, dict(KNOWN))
    assert booked == [when] and not handoff and "visita" in out.text and "visit" not in state
    assert lead["tentative_date"] == "2027-03-20"  # la fecha de la visita no es la del evento


@pytest.mark.parametrize("text", ["¿tienen cita disponible?", "me puedes agendar una visita", "¿podemos ir a conocer el jardín?", "Hola, una cita por favor"])
def test_formas_de_pedir_la_visita(text):
    assert commercial.wants_visit(text)


def test_pide_lo_que_falta_y_no_confunde_la_fecha_del_evento(booked, lead):  # noqa: F811
    out, state, _ = turn("quiero visitar el salón", dict(KNOWN))
    assert "Qué día y a qué hora" in out.text and booked == []
    out, state, _ = turn("el 10 de enero", state)
    assert "qué hora" in out.text and booked == [] and lead["tentative_date"] == "2027-03-20"
    out, state, _ = turn("a las 5", state)
    assert booked == ["2027-01-10T17:00"] and "10/01/2027" in out.text and "17:00" in out.text


def test_una_duda_a_media_cita_se_contesta(booked):
    _, state, _ = turn("quiero visitar el salón", dict(KNOWN))
    out, state, _ = turn("¿tienen estacionamiento?", state)
    assert out.text == "RAG"
    out, state, _ = turn("mañana a las 12", state)
    assert booked == [] and "¿te la anoto para el martes 22/12/2026 a las 12:00?" in out.text
    turn("sí", state)
    assert booked == ["2026-12-22T12:00"]


def test_la_visita_en_el_pasado_se_vuelve_a_pedir(booked):
    out, state, _ = turn("quiero una cita el 5/11/2026 a las 10 am", dict(KNOWN))
    assert "ya pasó" in out.text and "visit" in state


def test_quien_ya_tenia_visita_la_cambia(booked):
    turn("quiero una cita mañana a las 11", dict(KNOWN))
    out, _, _ = turn("quiero cambiar mi cita al sábado a las 12", dict(KNOWN))
    assert "cambié" in out.text


@pytest.mark.parametrize("text", ["¿tienen estacionamiento para las visitas de mi boda?", "la visita del año pasado estuvo bien", "no quiero cita", "gracias por la visita"])
def test_mencionar_una_visita_no_es_pedirla(text):
    assert not commercial.wants_visit(text)


def test_con_los_datos_del_evento_sigue_calificando_y_recuerda_la_visita(booked, lead):  # noqa: F811
    lead.update(tentative_date=None, missing=["fecha"])
    out, state, _ = turn("quiero ver el salón para una boda de 200 personas", {"greeted": True})
    assert "fecha tentativa" in out.text and "visita" in out.text and booked == []


BOTH = {"greeted": True, "asked": True, "wants": ["fecha", "invitados", "presupuesto"], "visit": {"day": None, "hour": None}}  # el bot pidió los datos y cuándo viene


@pytest.fixture
def new_lead(lead):  # noqa: F811
    lead.update(tentative_date=None, guest_count=None, budget=None, missing=["fecha", "invitados", "presupuesto"])
    return lead


def test_dia_y_hora_con_datos_del_evento_agenda_y_sigue_calificando(booked, new_lead):
    out, state, _ = turn("quiero visitar el salón mañana a las 11, somos 250 invitados", {"greeted": True})
    assert booked == [] and new_lead["guest_count"] == 250 and "fecha tentativa" in out.text and "¿te la anoto para el martes 22/12/2026 a las 11:00?" in out.text
    out, state, _ = turn("Sí, por favor", state)
    assert booked == ["2026-12-22T11:00"] and "Anoté tu visita" in out.text and "visit" not in state and "visit_offer" not in state


@pytest.mark.parametrize("text", ["el 20 de marzo, 200 personas, 300 mil", "20 de marzo, 200 personas y 300 mil", "20 de marzo"])
def test_los_datos_del_evento_no_son_la_visita(booked, new_lead, text):
    turn(text, dict(BOTH))
    assert booked == [] and new_lead["tentative_date"] == "2027-03-20" and ("200" not in text or (new_lead["guest_count"], new_lead["budget"]) == (200, 300000))


def test_contesta_las_dos_preguntas_en_un_mensaje(booked, new_lead):
    turn_and_yes("Somos 200 personas, presupuesto 300 mil, y puedo ir el sábado a las 11", dict(BOTH))
    assert booked == ["2026-12-26T11:00"] and (new_lead["guest_count"], new_lead["budget"], new_lead["tentative_date"]) == (200, 300000, None)


def test_cambiar_la_fecha_del_evento_a_media_cita(booked, lead):  # noqa: F811
    _, state, _ = turn("quiero visitar el salón", dict(KNOWN))
    turn("y quiero cambiar la fecha al 27 de marzo", state)
    assert booked == [] and lead["tentative_date"] == "2027-03-27"


@pytest.mark.parametrize("text", ["¿La música puede tocar hasta las 2 am?", "quiero cotizar, sería de 6 pm a 1 am", "¿abren a las 9?", "¿cuánto cuesta en sábado?",
                                  "¿puedo pagar el anticipo el viernes?", "¿El DJ termina a la 1 am?"])
def test_otra_pregunta_con_hora_o_dia_no_agenda(booked, monkeypatch, text):
    monkeypatch.setattr(tools, "estimate_quote", lambda *a: {"ok": False})
    monkeypatch.setattr(tools, "send_quotation", lambda *a: {"ok": False})
    for first in ("quiero visitar el salón el sábado", "quiero visitar el salón"):
        _, state, _ = turn(first, dict(KNOWN))
        out, _, _ = turn(text, state)
        assert booked == [] and "gustaría venir" not in out.text


@pytest.mark.parametrize("text,when", [
    ("quiero visitar el salón el sábado a las 5 y media", "2026-12-26T17:30"), ("quiero una cita el sábado a las 11 y cuarto", "2026-12-26T11:15"),
    ("quiero una cita mañana al cuarto para las 5", "2026-12-22T16:45"), ("quiero una cita el viernes 8 a las 11", "2027-01-08T11:00"),
    ("quiero una cita el sabado 16 a las 11", "2027-01-16T11:00"), ("quiero visitarlos el 24 a las 11", "2026-12-24T11:00"),
    ("Me das una cita para el lunes a las 11", "2026-12-28T11:00"), ("¿puedo pasar a verlos el sabado a las 12?", "2026-12-26T12:00")])
def test_la_hora_y_el_dia_exactos(booked, text, when):
    turn(text, dict(KNOWN))
    assert booked == [when]


def test_un_dia_que_no_cuadra_se_pregunta(booked):
    out, _, _ = turn("quiero una cita el martes 8 a las 11", dict(KNOWN))  # no hay martes 8 en los próximos dos meses
    assert booked == [] and "Qué día" in out.text


@pytest.mark.parametrize("text", ["Agendar cita", "Me pueden dar una cita?"])
def test_mas_formas_de_pedir_la_visita(text):
    assert commercial.wants_visit(text)


@pytest.mark.parametrize("text", ["quiero ver el salón en fotos", "¿se puede ver el jardín desde el salón?", "¿qué necesito llevar a la cita?", "¿cuándo es mi cita?",
                                  "quiero la cotización antes de mi cita", "necesito la cotizacion, mi cita es el lunes a las 5"])
def test_hablar_de_la_cita_no_es_pedirla(text):
    assert not commercial.wants_visit(text)


def test_primero_contesta_el_precio(booked, monkeypatch):
    monkeypatch.setattr(tools, "estimate_quote", lambda *a: {"ok": False, "choose": ["Barra nacional", "Barra premium"]})
    out, _, _ = turn("¿Cuánto cuesta la barra libre? También quiero ver el salón", dict(KNOWN))
    assert "Barra nacional" in out.text and "Qué día y a qué hora" in out.text


@pytest.mark.parametrize("text,when", [
    ("Mi boda es el sábado 20 de marzo de 2027 a las 6 pm, 200 personas. ¿Cuándo puedo visitar el salón?", []),
    ("Hola, quiero visitar el salón. Es para una boda el sábado 20 de marzo a las 5 de la tarde", []),
    ("Hola, quiero visitar el salón para una boda el sábado 20 de marzo a las 5 de la tarde", []),
    ("Boda de 200 personas el sábado 20 de marzo de 6 pm a 1 am, quiero agendar una visita", []),
    ("Quiero visitar el salón el sábado. Boda el 20 de marzo, 6 pm, 200 personas", []),
    ("Quiero visitar el salón, los XV son el 20 de marzo a las 19:00 y puedo ir el sábado a las 11", ["2026-12-26T11:00"]),
    ("Para mi boda quiero visitar el salón el sábado a las 11", []),  # puede ser la boda: pregunta
    ("Quiero una cita, el sábado, a las 11. Es boda el 20 de marzo a las 6 pm", ["2026-12-26T11:00"])])
def test_el_dia_y_la_hora_del_evento_no_son_los_de_la_visita(booked, new_lead, text, when):
    turn_and_yes(text, {})
    assert booked == when and new_lead["tentative_date"] in ("2027-03-20", None)


@pytest.mark.parametrize("what", ["un bautizo", "una graduación", "una posada", "mi cumpleaños", "una cena de empresa", "una primera comunión", "un baby shower", "mis quince años",
                                  "la despedida de mi jefa", "una boda", "unos XV", "festejar a mi papá", "celebrar los 50 años de mi mamá", "bautizar a mi hijo",
                                  "hacer una reunión familiar", "200 personas"])
def test_el_dia_de_cualquier_evento_no_es_el_de_la_visita(booked, new_lead, what):
    out, _, _ = turn(f"Hola, quiero visitar el salón para {what} el sábado a las 8 pm", {})
    assert booked == [] and "te gustaría venir" in out.text
    turn(f"Me gustaría conocer el lugar para {what} el 14 de febrero a las 2 pm", {})
    assert booked == []


@pytest.mark.parametrize("text", ["quiero una cita para el sábado a las 11", "quiero una cita para el próximo sábado a las 11", "quiero visitar el salón el sábado a las 11 de la mañana",
                                  "Hola, me gustaría conocer el salón con mi novio el sábado a las 11", "quiero una cita para la degustación el sábado a las 11"])
def test_para_el_sabado_si_es_la_visita(booked, text):
    turn(text, dict(KNOWN))
    assert booked == ["2026-12-26T11:00"]


@pytest.mark.parametrize("text", ["Voy a depositar el anticipo para el banquete el 5 de enero", "Puedo pagar el anticipo para mi bautizo el 5 de enero",
                                  "Quiero una cita para la degustación el 5 de enero a las 11", "Hago el pago para la graduación el 5 de enero"])
def test_la_fecha_de_un_pago_o_de_una_cita_no_cambia_la_del_evento(booked, lead, text):  # noqa: F811
    turn(text, dict(KNOWN))
    assert lead["tentative_date"] == "2027-03-20"


@pytest.mark.parametrize("text,event", [
    ("La boda es el 27 de marzo, a las 6 pm", "2027-03-27"), ("Mi fiesta es el 27 de marzo, a las 8 pm, somos 200", "2027-03-27"),
    ("Voy a pagar el anticipo el lunes, a las 10", "2027-03-20"), ("Mejor cambiamos la boda, el 27 de marzo", "2027-03-27")])
def test_la_respuesta_que_habla_del_evento_no_es_la_visita(booked, lead, text, event):  # noqa: F811
    for first in ("Quiero visitar el salón el sábado", "Quiero visitar el salón"):
        _, state, _ = turn(first, dict(KNOWN))
        _, state, _ = turn(text, state)
        assert booked == [] and lead["tentative_date"] == event and state["visit"]["hour"] is None


@pytest.mark.parametrize("text", ["perfecto, el sábado a las 11", "sí, puedo el sábado, a las 11", "somos 200 y puedo el sábado a las 11", "el sábado y a las 11"])
def test_formas_de_contestar_cuando_viene(booked, text):
    turn_and_yes(text, {**KNOWN, "visit": {"day": None, "hour": None}})
    assert booked == ["2026-12-26T11:00"]


def test_la_fecha_que_faltaba_del_evento_no_es_el_dia_de_la_visita(booked, new_lead):
    _, state, _ = turn("Es una boda para 200 invitados, quiero una cita a las 11", {})
    turn("20 de marzo", state)
    assert booked == [] and new_lead["tentative_date"] == "2027-03-20"


@pytest.mark.parametrize("text,when", [("Quiero visitar el salón con mi fiesta el sábado a las 8 pm", []), ("Necesito cambiar mi visita al viernes a las 4", ["2026-12-25T16:00"])])
def test_solo_se_agenda_lo_que_es_claro(booked, text, when):
    turn(text, dict(KNOWN))
    assert booked == when


@pytest.mark.parametrize("text,event", [
    ("El sábado 27 de marzo a las 6 pm, es la boda de mi hermana", "2027-03-27"), ("El 27 de marzo a las 8 pm, es la fiesta de mi papá", "2027-03-27"),
    ("El 27 de marzo a las 6 pm, ese día me caso", "2027-03-27"), ("El 27 de marzo a las 7 pm, es la nueva fecha de la boda", "2027-03-27"),
    ("El 27 de marzo, es la nueva fecha de la boda", "2027-03-27"), ("a las 6 pm, es la boda", "2027-03-20"), ("Prefiero que me marquen, puedo mañana a las 10", "2027-03-20"),
    ("Voy a pagar el anticipo, puedo el lunes a las 10", "2027-03-20"), ("Voy a pagar el anticipo, puedo el lunes a las 10. Quiero visitar el salón", "2027-03-20")])
def test_si_dice_algo_mas_no_agenda_sin_confirmar(booked, lead, text, event):  # noqa: F811
    for first in ("Quiero visitar el salón", "Quiero visitar el salón el sábado"):
        lead["tentative_date"] = "2027-03-20"
        _, state, _ = turn(first, dict(KNOWN))
        turn(text, state)
        assert booked == [] and lead["tentative_date"] == event


@pytest.mark.parametrize("text", ["sí, pero ¿tienen estacionamiento?", "no, gracias", "¿sí?", "gracias", "bien, gracias"])
def test_lo_que_no_es_un_si_no_agenda(booked, text):
    _, state, _ = turn("quiero visitar el salón mañana a las 11, somos 250 invitados", dict(KNOWN))
    _, state, _ = turn(text, state)
    turn("sí", state)  # la propuesta ya pasó
    assert booked == []


def test_a_la_propuesta_se_le_puede_cambiar_el_dia(booked):
    _, state, _ = turn("quiero visitar el salón mañana a las 11, somos 250 invitados", dict(KNOWN))
    turn("mejor el sábado a las 12", state)
    assert booked == ["2026-12-26T12:00"]


DATE_TAKEN = "Boda para 200 invitados el 20 de marzo, presupuesto 400 mil. Quiero visitar el salón, puedo el sábado a las 11"


@pytest.fixture
def taken(booked, new_lead, monkeypatch):
    """El 20 de marzo está ocupado y el bot ofrece el 27 de marzo y el 3 de abril."""
    new_lead["missing"] = []
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": [], "alternatives": ["2027-03-27", "2027-04-03"], "hold_hours": 48, "held": None, "max_capacity": None})
    out, state, _ = turn(DATE_TAKEN, {})
    assert "ocupada" in out.text and "¿te la anoto" in out.text
    return state


@pytest.mark.parametrize("answer, day", [("El 27 de marzo", "2027-03-27"), ("sí, el 27 de marzo", "2027-03-27"), ("Vamos por el 27 de marzo", "2027-03-27"),
                                         ("Vamos por el 27 de marzo a las 8 pm", "2027-03-27"),
                                         ("vamos por el próximo sábado 27 de marzo a las 8 pm", "2027-03-27"), ("vamos por favor el 27 de marzo", "2027-03-27"), ("¿y el 10 de abril?", "2027-04-10"),
                                         ("¿y el 10 de abril a las 8 pm?", "2027-04-10"), ("voy por el 27 de marzo a las 8 pm", "2027-03-27"),
                                         ("nos vamos al 27 de marzo a las 8 pm", "2027-03-27"), ("vamos mejor por el 10 de abril a las 8 pm", "2027-04-10"), ("mejor el 10 de abril", "2027-04-10")])
def test_si_la_fecha_esta_ocupada_la_que_contesta_es_la_del_evento(taken, booked, new_lead, answer, day):
    turn(answer, taken)
    assert booked == [] and new_lead["tentative_date"] == day


@pytest.mark.parametrize("answer, visit", [("el domingo a las 5 pm", "2026-12-27T17:00"), ("puedo el 5 de enero a las 11", "2027-01-05T11:00")])
def test_con_la_fecha_ocupada_todavia_puede_mover_la_visita(taken, booked, new_lead, answer, visit):
    turn(answer, taken)
    assert booked == [visit] and new_lead["tentative_date"] == "2027-03-20"


def test_si_la_fecha_se_libera_las_otras_ya_no_cuentan(taken, booked, new_lead, monkeypatch):
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": [{"location_id": "L1", "name": "Jardín"}], "alternatives": [], "hold_hours": 48, "held": None})
    _, state, _ = turn("ahora somos 150 invitados", taken)
    _, state, _ = turn("Quiero visitar el salón", state)
    turn("el 27 de marzo a las 11", state)
    assert booked == ["2027-03-27T11:00"] and new_lead["tentative_date"] == "2027-03-20"


@pytest.mark.parametrize("before, answer, day", [
    ("ahora somos 150 invitados", "¿y el 10 de abril a las 8 pm?", "2027-04-10"), ("ahora somos 150 invitados", "mejor el 10 de abril a las 8 pm", "2027-04-10"),
    ("¿y el 10 de abril?", "mejor el 27 de marzo a las 8 pm", "2027-03-27"), ("¿tienen estacionamiento?", "¿y el 10 de abril a las 8 pm?", "2027-04-10")])
def test_si_el_bot_ya_no_pregunta_por_la_visita_la_fecha_es_la_del_evento(taken, booked, new_lead, monkeypatch, before, answer, day):
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": [{"location_id": "L1", "name": "Jardín"}], "alternatives": [], "hold_hours": 48, "held": None})
    _, state, _ = turn(before, taken)
    turn(answer, state)
    assert booked == [] and new_lead["tentative_date"] == day


@pytest.mark.parametrize("answer, visit", [("el 5 de enero a las 11", "2027-01-05T11:00"), ("puedo el 5 de enero a las 11", "2027-01-05T11:00"),
                                           ("voy el 5 de enero al mediodía", "2027-01-05T12:00"), ("podemos ir el 5 de enero por la tarde, a las 5", "2027-01-05T17:00")])
@pytest.mark.parametrize("before", [None, "Boda para 200 invitados el 20 de marzo, presupuesto 400 mil"])
def test_si_solo_se_pregunto_por_la_visita_la_fecha_es_de_la_visita(booked, new_lead, before, answer, visit):
    state = turn(before, {})[1] if before else {}
    out, state, _ = turn("Quiero visitar el salón", state)
    assert out.text.endswith(commercial.VISIT_WHEN)
    turn(answer, state)
    assert booked == [visit] and new_lead.get("tentative_date") == ("2027-03-20" if before else None)
