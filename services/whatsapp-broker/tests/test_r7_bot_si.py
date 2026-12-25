"""#117 · El «sí» a la oferta de asesor, los botones «Apartar» de ofertas anteriores y «no tengo alergias» (PLAN_FASE3 §3; Op §2.1, §2.3, §3.3)."""
from datetime import date

import pytest

from app import bot, commercial, guest_notes, tools

TODAY = date(2026, 12, 25)
FREE = [{"location_id": "L1", "name": "Jardín Principal", "banquet_capacity": 500}]


@pytest.fixture
def core(monkeypatch):
    lead = {"lead_id": "x", "tenant": "Salón", "stage": "QUALIFIED", "has_current_event": False, "missing": [], "event_type": "BODA",
            "guest_count": 120, "tentative_date": None, "budget": "300000"}
    calls = {"handoff": [], "hold": []}

    def find(tenant_id, phone, contact_id=None, **args):
        lead.update({k: v for k, v in args.items() if k in lead})
        return lead

    def hold(tenant_id, lead_id, day, location_id):
        calls["hold"].append((day, location_id))
        return {"location": "Jardín Principal", "date": day}

    monkeypatch.setattr(tools, "find_or_create_lead", find)
    monkeypatch.setattr(tools, "handoff", lambda t, lead_id, reason: calls["handoff"].append(reason))
    monkeypatch.setattr(tools, "hold_date", hold)
    monkeypatch.setattr(tools, "check_availability", lambda t, day, guests, lead_id: {
        "date": day, "free": FREE, "alternatives": [], "hold_hours": 48, "held": None, "max_capacity": 500})
    return calls


def turn(text, state, reply_id=None):
    outs, state, _, handoff = commercial.respond("t", "+528112345678", "Ana", text, reply_id, state, TODAY,
                                                 answer=lambda *a: bot.Answer(bot.HANDOFF, "-", "-", True, [], 0))
    return outs[-1], state, handoff


@pytest.mark.parametrize("text", ["sí", "sí, por favor", "claro que sí", "¿y perros?"])
def test_tras_ofrecer_una_persona_el_si_o_el_segundo_sin_dato_pasan_a_asesor(core, text):
    out, state, handoff = turn("¿aceptan mascotas en la ceremonia?", {"greeted": True})
    assert out.text == bot.HANDOFF and not handoff
    out, _, handoff = turn(text, state)
    assert handoff and core["handoff"] and "asesor" in out.text and out.text != bot.HANDOFF


@pytest.mark.parametrize("text", ["no", "no, gracias", "gracias"])
def test_quien_no_quiere_a_la_persona_no_pasa_a_asesor(core, text):
    _, state, _ = turn("¿aceptan mascotas?", {"greeted": True})
    out, state, handoff = turn(text, state)
    assert not handoff and not core["handoff"] and out.text != bot.HANDOFF
    _, _, handoff = turn("sí", state)
    assert not handoff


def _two_offers():
    first, state, _ = turn("10 de abril 2027", {"greeted": True})
    second, state, _ = turn("¿y el 17 de abril 2027?", state)
    return first.buttons[0]["id"], second.buttons[0]["id"], state


def test_el_boton_de_una_oferta_anterior_no_aparta_la_fecha_nueva(core):
    old, _, state = _two_offers()
    out, state, _ = turn("Apartar Jardín Principal", state, old)
    assert core["hold"] == [] and "17/04/2027" in out.text and out.buttons
    out, _, _ = turn("Apartar Jardín Principal", state, out.buttons[0]["id"])
    assert core["hold"] == [("2027-04-17", "L1")] and "17/04/2027" in out.text


def test_el_boton_vigente_aparta_su_fecha(core):
    _, current, state = _two_offers()
    turn("Apartar Jardín Principal", state, current)
    assert core["hold"] == [("2027-04-17", "L1")]


def test_un_boton_enviado_sin_fecha_pide_confirmar_la_oferta_vigente(core):
    _, _, state = _two_offers()
    out, state, _ = turn("Apartar Jardín Principal", state, "hold:L1")
    assert core["hold"] == [] and "17/04/2027" in out.text and out.buttons
    turn("sí, apártala", state)
    assert core["hold"] == [("2027-04-17", "L1")]


def test_un_boton_sin_fecha_y_sin_oferta_avisa_que_ya_no_esta_vigente(core):
    out, _, _ = turn("Apartar Jardín Principal", {"greeted": True}, "hold:L1")
    assert core["hold"] == [] and "ya no está vigente" in out.text


@pytest.mark.parametrize("text", ["no tengo alergias", "No, no tenemos alergias, gracias", "no soy alérgico", "no soy alérgica a nada",
                                  "no tengo alergias a nada", "sin alergias"])
def test_decir_que_no_hay_alergias_no_guarda_una(text):
    assert guest_notes.keywords(text).kind == guest_notes.NoteKind.OTHER and guest_notes.also(text) == (None, False)


@pytest.mark.parametrize("text", ["soy alérgico a los mariscos", "no tengo alergias pero mi hijo no puede comer nuez", "no hay alergia a la nuez que no tenga"])
def test_una_alergia_avisada_se_sigue_guardando(text):
    assert guest_notes.keywords(text).kind == guest_notes.NoteKind.ALLERGY
