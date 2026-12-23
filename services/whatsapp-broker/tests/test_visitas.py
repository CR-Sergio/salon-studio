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
    turn("mañana a las 12", state)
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
