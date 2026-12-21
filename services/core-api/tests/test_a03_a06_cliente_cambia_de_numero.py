"""A03/A06: con dos contactos ligados al lead (la clienta cambió de número), el texto del vendedor y el PDF con el enlace
firmado de B04 van al mismo número: el del contacto que coincide con el teléfono actual del lead (Operativo §2.1)."""
import httpx
import pytest

from app import modules
from app.models import Lead, Quotation, QuotationStatus, UserRole, WaContact
from app.routers import whatsapp, whatsapp_portal

P1, P2 = "+525510000301", "+525510000302"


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


def test_cliente_cambia_de_numero_y_escribe_desde_el_nuevo(client, env, db):
    tid, ch = env["tid"], env["channel"]
    lead = Lead(tenant_id=tid, first_name="Ana", phone=P1)
    db.add(lead)
    db.flush()
    db.add(WaContact(tenant_id=tid, channel_id=ch.id, phone=P1, lead_id=lead.id, mode="BOT"))
    q = Quotation(tenant_id=tid, lead_id=lead.id, quote_number="COT-0301", status=QuotationStatus.SENT)
    db.add(q)
    db.commit()
    assert client.patch(f"/api/v1/crm/leads/{lead.id}", json={"phone": P2}, headers=env["h"]).status_code == 200
    db.add(WaContact(tenant_id=tid, channel_id=ch.id, phone=P2, lead_id=lead.id, mode="HUMAN"))
    db.commit()
    assert client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/messages", json={"text": "hola"}, headers=env["h"]).status_code == 200
    assert client.post(f"/api/v1/whatsapp/quotations/{q.id}/send", headers=env["h"]).status_code == 200
    assert [j["phone"] for j in env["jobs"]] == [P2, P2]
    conversation = client.get(f"/api/v1/whatsapp/leads/{lead.id}/conversation", headers=env["h"]).json()
    assert conversation["mode"] == "HUMAN"
