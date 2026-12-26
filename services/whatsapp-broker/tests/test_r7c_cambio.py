"""El «sí» a «Ese día también tenemos libre X: ¿lo cambiamos?» cambia el apartado (Op §2.1; PLAN_FASE3 §3)."""
import pytest

from app import tools
from tests.test_r7_bot_si import core, turn  # noqa: F401

DAY = "2027-04-17"
IMPERIAL = {"location_id": "L2", "name": "Salón Imperial", "banquet_capacity": 500}
TERRAZA = {"location_id": "L3", "name": "Terraza Real", "banquet_capacity": 400}


def _outgrown(monkeypatch, *free):
    held = {"location_id": "L1", "name": "Jardín Principal", "banquet_capacity": 200, "hold_hours": 40}
    monkeypatch.setattr(tools, "check_availability", lambda *a: {
        "date": DAY, "free": list(free), "alternatives": [], "hold_hours": 48, "held": held, "max_capacity": 500})
    out, state, _ = turn("ahora somos 300 invitados", {"greeted": True, "checked": DAY, "held": DAY, "size": 120})
    assert "¿lo cambiamos?" in out.text
    return state


@pytest.fixture
def held_lead(core):  # noqa: F811
    tools.find_or_create_lead("t", None, tentative_date=DAY)
    return core


@pytest.mark.parametrize("text", ["sí", "Sí, por favor", "claro que sí", "va"])
def test_el_si_a_lo_cambiamos_cambia_el_apartado(held_lead, monkeypatch, text):
    state = _outgrown(monkeypatch, IMPERIAL)
    out, _, _ = turn(text, state)
    assert held_lead["hold"] == [(DAY, "L2")] and "17/04/2027" in out.text


def test_el_si_con_dos_recintos_pide_elegir(held_lead, monkeypatch):
    state = _outgrown(monkeypatch, IMPERIAL, TERRAZA)
    out, state, _ = turn("sí", state)
    assert held_lead["hold"] == [] and [b["id"] for b in out.buttons[:2]] == [f"hold:L2:{DAY}", f"hold:L3:{DAY}"]
    turn("Terraza Real", state)
    assert held_lead["hold"] == [(DAY, "L3")]


@pytest.mark.parametrize("text", ["no", "¿aceptan perros?"])
def test_lo_que_no_es_un_si_no_cambia_nada(held_lead, monkeypatch, text):
    state = _outgrown(monkeypatch, IMPERIAL)
    _, state, _ = turn(text, state)
    turn("sí", state)
    assert held_lead["hold"] == []
