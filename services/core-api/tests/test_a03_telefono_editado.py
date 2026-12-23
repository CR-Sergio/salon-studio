"""A03 Conversación: el mensaje del vendedor va al contacto de la conversación tomada, no al teléfono actual del lead (Operativo §2.1)."""
import uuid

import httpx
import pytest

from app import modules
from app.clock import now_utc
from app.models import Lead, UserRole, WaContact
from app.routers import whatsapp, whatsapp_portal

PHONE_A = "+525510000101"
PHONE_B = "+525510000102"


def test_mensaje_del_vendedor_va_al_contacto_tomado_aunque_se_edite_el_telefono_del_lead(client, make_user, db, monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", True)
    jobs = []

    def broker(path, payload, timeout=30):
        jobs.append(payload)
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(whatsapp_portal, "_signed_post", broker)
    admin, h = make_user(role=UserRole.ADMIN)
    channel = whatsapp.simulator_channel(db, admin.tenant_id)
    lead_a = Lead(tenant_id=admin.tenant_id, first_name="Ana", phone=PHONE_A)
    lead_b = Lead(tenant_id=admin.tenant_id, first_name="Beto", phone=PHONE_B)
    db.add_all([lead_a, lead_b])
    db.flush()
    db.add_all([WaContact(tenant_id=admin.tenant_id, channel_id=channel.id, phone=PHONE_A, lead_id=lead_a.id, last_inbound_at=now_utc()),
                WaContact(tenant_id=admin.tenant_id, channel_id=channel.id, phone=PHONE_B, lead_id=lead_b.id, last_inbound_at=now_utc())])
    db.commit()
    base = f"/api/v1/whatsapp/leads/{lead_a.id}/conversation"
    assert client.post(f"{base}/mode", json={"mode": "HUMAN"}, headers=h).status_code == 200
    assert client.patch(f"/api/v1/crm/leads/{lead_a.id}", json={"phone": PHONE_B}, headers=h).status_code == 200
    assert client.post(f"{base}/messages", json={"text": "mensaje privado A"}, headers=h).status_code == 200
    assert [j["phone"] for j in jobs] == [PHONE_A]
