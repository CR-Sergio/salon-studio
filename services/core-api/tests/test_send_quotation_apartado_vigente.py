"""Fix #36 · C01b: send-quotation no manda una propuesta cuya fecha o recinto no son los del apartado vigente del lead."""
from datetime import date, timedelta

from tests.test_sprint10 import DAY, _sent_quotation, env, tool  # noqa: F401  (fixture)


def test_send_quotation_no_manda_la_propuesta_de_la_fecha_vieja(client, env):  # Operativo §2.1, DEC Sprint 10
    lead, sent = _sent_quotation(client, env)
    other = client.post("/api/v1/locations", json={"name": "Jardín", "banquet_capacity": 300}, headers=env["h"]).json()
    new_day = date.fromisoformat(DAY) + timedelta(days=7)
    assert tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=new_day.isoformat(), location_id=other["id"]).status_code == 200
    r = tool(client, "send-quotation", env["tid"], lead_id=lead["lead_id"]).json()
    assert r["ok"] is False, r
