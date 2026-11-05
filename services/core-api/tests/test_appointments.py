"""Citas (Operativo §2.1, APPOINTMENTS de DEC) y bitácora del lead (A03, Operativo §2.6)."""
from datetime import datetime, timedelta, timezone

from app.models import Location, UserRole
from tests.test_leads import NEW_LEAD

SOON = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)


def _lead(client, h):
    return client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()


def test_agendar_reagendar_y_proxima_cita_en_el_kanban(client, make_user):
    _, h = make_user()
    lead = _lead(client, h)
    url = f"/api/v1/crm/leads/{lead['id']}/appointments"
    later = client.post(url, json={"title": "Degustación", "scheduled_at": (SOON + timedelta(days=5)).isoformat()}, headers=h).json()
    first = client.post(url, json={"title": "Recorrido de salón", "scheduled_at": SOON.isoformat()}, headers=h).json()
    client.post(url, json={"title": "Pasada", "scheduled_at": (SOON - timedelta(days=10)).isoformat()}, headers=h)
    assert first["status"] == "SCHEDULED"
    assert [a["title"] for a in client.get(url, headers=h).json()] == ["Pasada", "Recorrido de salón", "Degustación"]

    kanban = client.get("/api/v1/crm/leads", headers=h).json()[0]
    assert kanban["next_appointment"]["id"] == first["id"]  # la más próxima, no la pasada

    # cancelar la próxima: ahora la siguiente es la degustación
    r = client.patch(f"{url}/{first['id']}", json={"status": "CANCELLED"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert client.get(f"/api/v1/crm/leads/{lead['id']}", headers=h).json()["next_appointment"]["id"] == later["id"]
    assert client.patch(f"{url}/{later['id']}", json={"scheduled_at": None}, headers=h).status_code == 422


def test_citas_respetan_tenant_y_archivado(client, make_user, db):
    admin, h = make_user(role=UserRole.ADMIN)
    other, h_other = make_user()
    lead = _lead(client, h)
    url = f"/api/v1/crm/leads/{lead['id']}/appointments"
    foreign_loc = Location(name="Ajeno", tenant_id=other.tenant_id)
    db.add(foreign_loc)
    db.commit()
    appt = {"title": "Cita", "scheduled_at": SOON.isoformat()}
    assert client.post(url, json={**appt, "location_id": str(foreign_loc.id)}, headers=h).status_code == 422
    assert client.post(url, json=appt, headers=h_other).status_code == 404
    assert client.get(url, headers=h_other).status_code == 404
    created = client.post(url, json=appt, headers=h).json()
    assert client.patch(f"{url}/{created['id']}", json={"status": "DONE"}, headers=h_other).status_code == 404
    client.delete(f"/api/v1/crm/leads/{lead['id']}", headers=h)
    assert client.post(url, json=appt, headers=h).status_code == 409  # archivado: solo consulta
    assert len(client.get(url, headers=h).json()) == 1


def test_bitacora_registra_lo_que_pasa(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    lead = _lead(client, h)
    base = f"/api/v1/crm/leads/{lead['id']}"
    client.patch(base, json={"guest_count": 250, "next_action": "Llamar"}, headers=h)
    client.patch(base, json={"guest_count": 250}, headers=h)  # sin cambios: no registra
    client.patch(base + "/stage", json={"stage": "CONTACTED"}, headers=h)
    client.post(base + "/appointments", json={"title": "Recorrido", "scheduled_at": SOON.isoformat()}, headers=h)
    client.delete(base, headers=h)
    log = client.get(base + "/activity", headers=h).json()
    kinds = sorted(a["kind"] for a in log)
    assert kinds == ["APPOINTMENT", "ARCHIVED", "CREATED", "STAGE_CHANGED", "UPDATED"]
    descriptions = {a["kind"]: a["description"] for a in log}
    assert descriptions["UPDATED"] == "Editó invitados, próxima acción"
    assert descriptions["STAGE_CHANGED"] == "Movió de Nuevo a Contactado"


def test_bitacora_de_otro_tenant_no_se_ve(client, make_user):
    _, h = make_user()
    _, h_other = make_user()
    lead = _lead(client, h)
    assert client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=h_other).status_code == 404
