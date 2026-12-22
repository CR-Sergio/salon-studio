"""#32 · EVENT_DETAILS: la fecha límite del RSVP no puede ser posterior a la fecha del evento (DEC Q2/Q3)."""
from datetime import timedelta

from tests.test_sprint11 import DETAILS, env  # noqa: F401


def put(client, env, deadline):
    return client.put(f"/api/v1/events/{env['eid']}/details", json={**DETAILS, "rsvp_deadline": deadline.isoformat()}, headers=env["h"])


def test_32_fecha_limite_posterior_al_evento_se_rechaza_y_no_se_guarda(client, env):
    event_date = env["ev"].event_date
    assert put(client, env, event_date + timedelta(days=1)).status_code == 422
    assert client.get(f"/api/v1/events/{env['eid']}/details", headers=env["h"]).json()["configured"] is False


def test_32_fecha_limite_el_dia_del_evento_o_antes_se_acepta(client, env):
    event_date = env["ev"].event_date
    assert put(client, env, event_date).status_code == 200
    assert put(client, env, event_date - timedelta(days=1)).status_code == 200
