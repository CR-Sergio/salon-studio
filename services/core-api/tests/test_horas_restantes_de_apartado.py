"""Fix #47 · si el apartado ya existía, B04 y el bot dicen las horas que le quedan, no las de la regla (Operativo §3.1)."""
import uuid
from datetime import timedelta

from app import clock, proposals
from tests.test_horas_de_apartado import _horas
from tests.test_sprint10 import DAY, _sent_quotation, env, tool  # noqa: F401  (fixture)


def test_b04_y_el_bot_dicen_las_horas_que_le_quedan_al_apartado(client, env, monkeypatch):
    _horas(client, env, 6)
    lead, q = _sent_quotation(client, env)
    later = clock.now_utc() + timedelta(hours=5)
    monkeypatch.setattr(clock, "now_utc", lambda: later)
    held = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"]).json()
    assert held["hold_hours"] == 1
    page = client.get(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}").json()
    assert page["hold_hours"] == 1
