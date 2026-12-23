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
    assert "tu Bautizo" in text and lead["sent"][-1]["text"] == "Un bautizo"


def test_sin_recintos_dados_de_alta_pasa_a_un_asesor_y_no_dice_que_esta_ocupado(lead):
    lead["missing"] = []
    text, _, handoff = turn("Quiero el 20 de marzo de 2027", {"greeted": True})
    assert handoff and "ocupada" not in text and "asesor de Los Olivos" in text and lead["handoffs"]
