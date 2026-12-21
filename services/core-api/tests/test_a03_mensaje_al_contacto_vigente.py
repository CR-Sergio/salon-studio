"""A03 (#51): el texto del vendedor sale al contacto de la conversación (contacts_of()[0]), el mismo que el PDF y el render.
Si ese contacto está con el bot, 409 aunque otro contacto viejo del lead siga tomado (Operativo §2.1)."""
import httpx
import pytest

from app import modules
from app.models import Lead, UserRole, WaContact
from app.routers import whatsapp, whatsapp_portal

P1, P2 = "+525510009301", "+525510009302"


@pytest.fixture
def env(client, make_user, db, monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", True)
    jobs = []

    def broker(path, payload, timeout=30):
        jobs.append(payload)
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(whatsapp_portal, "_signed_post", broker)
    admin, h = make_user(role=UserRole.ADMIN)
    channel = whatsapp.simulator_channel(db, admin.tenant_id)
    return {"h": h, "jobs": jobs, "tid": admin.tenant_id, "channel": channel}


def test_contacto_vigente_en_bot_no_manda_al_contacto_viejo_tomado(client, env, db):
    tid, ch, h = env["tid"], env["channel"], env["h"]
    lead = Lead(tenant_id=tid, first_name="Ana", phone=P1)
    db.add(lead)
    db.flush()
    db.add(WaContact(tenant_id=tid, channel_id=ch.id, phone=P1, lead_id=lead.id, mode="BOT"))
    db.commit()
    assert client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/mode", json={"mode": "HUMAN"}, headers=h).status_code == 200
    assert client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": P2}, headers=h).status_code == 200
    db.add(WaContact(tenant_id=tid, channel_id=ch.id, phone=P2, lead_id=lead.id, mode="BOT"))
    db.commit()
    assert client.get(f"/api/v1/whatsapp/leads/{lead.id}/conversation", headers=h).json()["mode"] == "BOT"

    r = client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/messages", json={"text": "hola"}, headers=h)
    assert (r.status_code, env["jobs"]) == (409, [])

    assert client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/mode", json={"mode": "HUMAN"}, headers=h).status_code == 200
    assert client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/messages", json={"text": "hola"}, headers=h).status_code == 200
    assert [j["phone"] for j in env["jobs"]] == [P2]
