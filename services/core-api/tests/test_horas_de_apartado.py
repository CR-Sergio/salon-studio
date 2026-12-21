"""Fix #13 · el apartado tentativo se configura en A07 (Operativo §3.1): B04 y el bot reciben las horas de la regla."""
import uuid

from app import proposals
from tests.test_sprint10 import DAY, _c01, _sent_quotation, env, tool  # noqa: F401  (fixture)

URL = "/api/v1/business-rules"


def _horas(client, env, hours):
    rules = client.get(URL, headers=env["h"]).json()
    rules.pop("updated_at")
    assert client.put(URL, json={**rules, "tentative_hold_hours": hours}, headers=env["h"]).status_code == 200


def test_la_propuesta_publica_trae_las_horas_de_apartado_de_la_regla(client, env):
    _horas(client, env, 6)
    _, q = _sent_quotation(client, env)
    page = client.get(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}").json()
    assert page["hold_hours"] == 6


def test_el_bot_recibe_las_horas_de_la_regla_al_ofrecer_y_al_apartar(client, env):
    _horas(client, env, 6)
    lead = _c01(client, env)
    free = tool(client, "check-availability", env["tid"], date=DAY, lead_id=lead["lead_id"]).json()
    assert free["hold_hours"] == 6
    held = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"]).json()
    assert held["hold_hours"] == 6
