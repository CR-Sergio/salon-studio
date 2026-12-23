"""El estimado del bot solo suma lo que el cliente nombró (#84), la cita (#85) y el apartado propio (#73, #81) · Operativo §2.1."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import clock
from app.models import Appointment
from tests.test_sprint10 import DAY, env, tool  # noqa: F401

ITEMS = [("BEBIDAS", "Barra libre nacional"), ("BEBIDAS", "Barra libre internacional premium (8 horas)"), ("LOGISTICA_PERSONAL", "Hora extra de salón"),
         ("BEBIDAS", "Hora extra de barra libre"), ("VAJILLA_CRISTALERIA", "Plato base cristal con filo dorado"),
         ("VAJILLA_CRISTALERIA", "Copa de cristal con filo de oro"), ("LOGISTICA_PERSONAL", "Coordinador de evento")]


@pytest.fixture
def ask(client, env):  # noqa: F811
    for i, (category, name) in enumerate(ITEMS):
        assert client.post("/api/v1/catalog/items", json={"sku": f"X{i}", "category": category, "item_name": name, "unit_price": "100", "charge_unit": "POR_EVENTO"},
                           headers=env["h"]).status_code == 201
    return lambda text: tool(client, "estimate-quote", env["tid"], guest_count=100, text=text).json()


@pytest.mark.parametrize("text,names", [
    ("¿cuánto cuesta la copa de cristal con filo de oro?", {"Copa de cristal con filo de oro"}),
    ("¿cuánto sale la hora extra de barra libre?", {"Hora extra de barra libre"}),
    ("¿cuánto cuesta la barra libre nacional?", {"Barra libre nacional"}),
    ("¿precio de la barra libre internacional y la copa de oro?", {"Barra libre internacional premium (8 horas)", "Copa de cristal con filo de oro"}),
    ("¿cuánto cuesta el coordinador?", {"Coordinador de evento"})])
def test_solo_entra_lo_que_nombro(ask, text, names):
    assert {i["name"] for i in ask(text)["items"]} == names


@pytest.mark.parametrize("text", ["¿cuánto me sale un evento así?", "¿cuánto cuesta el salón por 5 horas?", "¿tienen fecha libre y qué precio tiene?"])
def test_una_palabra_general_no_nombra_un_concepto(ask, text):
    assert ask(text)["ok"] is False


def test_si_hay_dos_iguales_pide_elegir(ask):
    r = ask("¿cuánto cuesta la barra libre?")
    assert r["ok"] is False and set(r["choose"]) == {"Barra libre nacional", "Barra libre internacional premium (8 horas)"}


def test_el_numero_del_nombre_distingue_dos_conceptos(client, env, ask):  # noqa: F811
    for n in (3, 4):
        client.post("/api/v1/catalog/items", json={"sku": f"T{n}", "category": "BANQUETE", "item_name": f"Banquete {n} tiempos", "unit_price": "100", "charge_unit": "POR_EVENTO"},
                    headers=env["h"])
    assert [i["name"] for i in ask("¿cuánto cuesta el banquete de 3 tiempos?")["items"]] == ["Banquete 3 tiempos"]


def _lead(client, env, phone="+528112340000", **args) -> str:
    return tool(client, "find-or-create-lead", env["tid"], phone, first_name="Ana", **args).json()["lead_id"]


def test_la_disponibilidad_dice_que_recinto_tiene_apartado(client, env):  # noqa: F811
    lead_id = _lead(client, env, guest_count=250, tentative_date=DAY)
    ask = lambda who, guests: tool(client, "check-availability", env["tid"], date=DAY, guest_count=guests, lead_id=who).json()["held"]  # noqa: E731
    assert ask(lead_id, 250) is None
    tool(client, "hold-date", env["tid"], lead_id=lead_id, date=DAY, location_id=env["loc"]["id"])
    for guests in (250, 400):  # aunque la lista ya no quepa
        assert ask(lead_id, guests) == {"location_id": env["loc"]["id"], "name": "Salón Gran Imperial", "banquet_capacity": 300, "hold_hours": 48}
    assert ask(_lead(client, env, "+528112340001"), 250) is None


def test_la_cita_repetida_no_se_duplica_y_otra_hora_la_cambia(client, env, db):  # noqa: F811
    lead_id = _lead(client, env)
    day = clock.tenant_today(db, env["tid"]) + timedelta(days=3)
    for hour, rescheduled in (("11:00", False), ("11:00", False), ("17:00", True)):  # hora del salón, sin zona
        r = tool(client, "book-appointment", env["tid"], lead_id=lead_id, when=f"{day}T{hour}").json()
        assert r["rescheduled"] is rescheduled
    [appt] = db.scalars(select(Appointment).where(Appointment.lead_id == lead_id)).all()
    assert appt.scheduled_at.astimezone(clock.tenant_zone(db, env["tid"])).strftime("%Y-%m-%dT%H:%M") == f"{day}T17:00"
