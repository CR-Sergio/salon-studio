"""#124 · EVENT_DETAILS (P-44): guardar con datos viejos no borra lo que otro cambió (mismo patrón `seen` que GuestPatch)."""
from tests.test_sprint11 import DETAILS, env  # noqa: F401


def test_124_guardar_con_datos_viejos_responde_409_y_conserva_el_cambio_del_salon(client, env):
    url = f"/api/v1/events/{env['eid']}/details"
    assert client.put(url, json=DETAILS, headers=env["h"]).status_code == 200
    seen = client.get(url, headers=env["host_h"]).json()
    seen.pop("configured")

    assert client.put(url, json={**DETAILS, "reception_time": "20:30:00"}, headers=env["h"]).status_code == 200
    r = client.put(url, json={**DETAILS, "parking": "Calle lateral", "seen": seen}, headers=env["host_h"])

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "EVENT_DETAILS_CHANGED"
    now = client.get(url, headers=env["h"]).json()
    assert (now["reception_time"], now["parking"]) == ("20:30:00", DETAILS["parking"])

    now.pop("configured")
    r = client.put(url, json={**DETAILS, "reception_time": "20:30:00", "parking": "Calle lateral", "seen": now}, headers=env["host_h"])
    assert r.status_code == 200, r.text
