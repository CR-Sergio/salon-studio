"""A03 Bitácora: el estado de la cita se registra con su etiqueta en español, no con el valor del enum (Operativo §2.1)."""
from datetime import datetime, timedelta, timezone

from tests.test_leads import NEW_LEAD

SOON = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)


def test_bitacora_muestra_el_estado_de_la_cita_en_espanol(client, make_user):
    _, h = make_user()
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()
    url = f"/api/v1/crm/leads/{lead['id']}/appointments"
    appt = client.post(url, json={"title": "Cita", "scheduled_at": SOON.isoformat()}, headers=h).json()
    assert client.patch(f"{url}/{appt['id']}", json={"status": "CONFIRMED"}, headers=h).status_code == 200
    texts = [a["description"] for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=h).json()]
    update = next(t for t in texts if t.startswith("Actualizó la cita"))
    assert "(Confirmada," in update
    assert "CONFIRMED" not in update
