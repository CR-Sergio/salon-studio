"""C01 · fecha ya pasada, la misma fecha otra vez, más invitados que el recinto más grande y propuesta vencida por fecha."""
from datetime import date

import pytest

from app import commercial, tools

TODAY = date(2026, 12, 21)
FREE = [{"location_id": "L1", "name": "Salón Gran Imperial", "banquet_capacity": 500}]


@pytest.fixture
def lead(monkeypatch):
    row = {"lead_id": "x", "tenant": "Salón", "stage": "QUALIFIED", "has_current_event": False, "missing": [], "event_type": "BODA",
           "guest_count": 250, "tentative_date": "2027-03-20", "budget": "400000"}

    def find(tenant_id, phone, contact_id=None, **args):
        row.update({k: v for k, v in args.items() if k in row and not (k == "tentative_date" and v < TODAY.isoformat())})
        return row

    monkeypatch.setattr(tools, "find_or_create_lead", find)
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": FREE if guests <= 500 else [], "alternatives": [], "hold_hours": 48, "held": None, "max_capacity": 500})
    return row


def turn(text, state, reply_id=None):
    outs, state, _, handoff = commercial.respond("t", "+528112345678", "Ana", text, reply_id, state, TODAY,
                                                 answer=lambda *a: commercial.bot.Answer("RAG", "-", "-", False, [], 0))
    return outs[-1], state, handoff


def test_volver_a_la_misma_fecha_la_ofrece_otra_vez(lead):
    _, state, _ = turn("20 de marzo de 2027", {})
    _, state, _ = turn("Ver otra fecha", state, "otra_fecha")
    out, state, _ = turn("mejor sí el 20 de marzo de 2027", state)
    assert "disponible" in out.text and out.buttons
    out, _, _ = turn("¿tienen estacionamiento?", state)
    assert out.text == "RAG"


def test_avisa_que_la_fecha_ya_paso(lead):
    out, state, _ = turn("mejor el 5 de noviembre de 2026", {"greeted": True, "checked": "2027-03-20"})
    assert "ya pasó" in out.text and "05/11/2026" in out.text


def test_mas_invitados_que_el_recinto_mas_grande_no_es_fecha_ocupada(lead):
    out, state, _ = turn("somos 600 personas", {"greeted": True})
    assert "500" in out.text and "ocupada" not in out.text
    out, state, _ = turn("¿tienen estacionamiento?", state)
    assert out.text == "RAG"
    out, _, _ = turn("entonces 450 personas", state)
    assert "disponible" in out.text


def test_no_ofrece_aceptar_una_propuesta_cuya_fecha_ya_paso(lead, monkeypatch):
    monkeypatch.setattr(tools, "estimate_quote", lambda *a: {"ok": False})
    monkeypatch.setattr(tools, "send_quotation", lambda *a: {"ok": True, "folio": "COT-1", "proposal_url": "http://x", "event_status": None, "date_passed": True})
    out, _, _ = turn("¿cuánto cuesta?", {"greeted": True})
    assert "ya pasó" in out.text and "aceptarla" not in out.text


def test_si_crece_la_lista_despues_de_la_oferta_se_revisa_el_recinto(lead):
    _, state, _ = turn("20 de marzo de 2027", {})
    out, state, _ = turn("siempre somos 700 personas", state)
    assert "500" in out.text and "offer" not in state


def test_mencionar_la_fecha_ya_apartada_no_la_vuelve_a_ofrecer(lead, monkeypatch):
    monkeypatch.setattr(tools, "hold_date", lambda t, lead_id, day, loc: {"location": "Salón Gran Imperial", "date": day})
    _, state, _ = turn("20 de marzo de 2027", {})
    _, state, _ = turn("Apartar", state, "hold:L1")
    out, _, _ = turn("gracias, nos vemos el 20 de marzo de 2027", state)
    assert out.text == "RAG"


def test_despues_del_aviso_de_cupo_entiende_la_cifra_sola(lead):
    _, state, _ = turn("20 de marzo de 2027 somos 700 personas", {})
    out, _, _ = turn("300", state)
    assert "300" in out.text and out.buttons


def test_si_no_entiende_la_cifra_la_vuelve_a_pedir_sin_ofrecer_la_fecha(lead):
    lead.update(guest_count=None, missing=["invitados"])
    state = {"greeted": True, "asked": True, "wants": ["invitados"]}
    out, state, _ = turn("pues 9 familias", state)
    assert "cuántos invitados" in out.text and not out.buttons
    lead["missing"] = []
    out, _, _ = turn("250", state)
    assert "250 invitados" in out.text and out.buttons


def test_a_un_cliente_con_evento_no_le_pregunta_los_invitados(lead):
    lead.update(guest_count=None, missing=["invitados"], has_current_event=True, stage="WON")
    out, _, _ = turn("cambien la mesa 5 por favor", {"greeted": True, "asked": True, "checked": "2027-03-20"})
    assert out.text == "RAG"
