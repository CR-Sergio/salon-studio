"""Personalización por empresa (DEC 23/12/2026): el bot con los tipos de evento de la empresa y sin recintos todavía."""
from datetime import date

import pytest

from app import commercial, tools

TODAY = date(2026, 12, 21)


@pytest.fixture
def lead(monkeypatch):
    row = {"lead_id": "x", "tenant": "Los Olivos", "stage": "NEW", "has_current_event": False, "missing": ["tipo de evento"], "event_type": None,
           "guest_count": 250, "tentative_date": "2027-03-20", "budget": "400000", "said_event_type": None}
    sent = []

    def find(tenant_id, phone, contact_id=None, **args):
        sent.append(args)
        if "bautizo" in (args.get("text") or "").lower():
            row.update(said_event_type="OTRO", event_type="OTRO", event_type_label="Bautizo", missing=["fecha"], tentative_date=None)
        return row

    row["sent"], row["handoffs"] = sent, []
    monkeypatch.setattr(tools, "find_or_create_lead", find)
    monkeypatch.setattr(tools, "handoff", lambda t, lead_id, reason: row["handoffs"].append(reason))
    monkeypatch.setattr(tools, "check_availability", lambda *a: {"date": "2027-03-20", "free": [], "alternatives": [], "hold_hours": 48,
                                                                 "no_locations": True, "max_capacity": None})
    return row


def turn(text, state):
    outs, state, _, handoff = commercial.respond("t", "+528112345678", "Ana", text, None, state, TODAY,
                                                 answer=lambda *a: commercial.bot.Answer("RAG", "-", "-", False, [], 0))
    return outs[-1].text, state, handoff


def test_un_tipo_con_el_nombre_de_la_empresa_si_se_entiende(lead):
    _, state, _ = turn("Hola", {})
    text, _, _ = turn("Un bautizo", state)
    assert "tu Bautizo" in text and lead["sent"][-1]["text"].strip() == "un bautizo"


def test_sin_recintos_dados_de_alta_pasa_a_un_asesor_y_no_dice_que_esta_ocupado(lead):
    lead["missing"] = []
    text, _, handoff = turn("Quiero el 20 de marzo de 2027", {"greeted": True})
    assert handoff and "ocupada" not in text and "asesor de Los Olivos" in text and lead["handoffs"]


@pytest.mark.parametrize("text,kept,gone,corrects", [
    ("perdón, no es cena de empresa, es un congreso", "congreso", "cena", True),
    ("Hola, no es un bautizo, es una boda", "boda", "bautizo", True),
    ("no es boda es un bautizo", "bautizo", "boda", True),
    ("no queremos boda, queremos bautizo", "bautizo", "boda", False),
    ("queremos una boda en vez de un bautizo", "boda", "bautizo", False),
    ("mejor un bautizo", "bautizo", "boda", True),
    ("el aniversario de bodas de mis papás", "aniversario", "bodas", False),
    ("el cumpleaños de XV años de mi hija", "xv", "cumpleanos", False),
    ("si no es mucha molestia quiero informes para un bautizo", "bautizo", "mucha", True),
    ("aún no es seguro pero queremos un bautizo", "bautizo", "seguro", True),
])
def test_lo_que_el_cliente_descarta_no_llega_como_tipo_de_evento(text, kept, gone, corrects):
    said = commercial.said_event(text)
    words = said["text"].replace(",", " ").split()
    assert kept in words and gone not in words and said["corrects_type"] == corrects


def _free(monkeypatch):
    monkeypatch.setattr(tools, "check_availability", lambda *a: {"date": "2027-03-20", "free": [{"location_id": "l", "name": "Jardín"}], "alternatives": []})


def test_un_tipo_que_la_empresa_no_ofrece_pasa_a_un_asesor_y_no_se_aparta(lead, monkeypatch):
    _free(monkeypatch)
    lead.update(missing=[], event_type="BODA", event_type_offered=False)
    text, state, handoff = turn("Quiero una boda el 20 de marzo de 2027", {"greeted": True})
    assert handoff and lead["handoffs"] == ["la empresa no ofrece ese tipo de evento"] and "offer" not in state


@pytest.mark.parametrize("text,offered", [("Quiero una boda el 20 de marzo de 2027", True), ("¿Son una empresa seria? Busco lugar para el 20 de marzo de 2027", False)])
def test_un_tipo_que_si_ofrece_o_una_duda_no_corta_la_conversacion(lead, monkeypatch, text, offered):
    _free(monkeypatch)
    lead.update(missing=[], event_type="CORPORATIVO", event_type_offered=offered)
    _, state, handoff = turn(text, {"greeted": True})
    assert not handoff and "offer" in state
