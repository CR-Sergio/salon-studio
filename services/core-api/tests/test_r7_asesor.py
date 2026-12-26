# Issue #115 · PLAN_FASE3 §3: cuando el cliente queda esperando a una persona, el salón se entera
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import modules
from app.models import Lead, LeadStage, Tenant, WaChannel, WaContact, WaMessage

T0 = datetime.now(timezone.utc) - timedelta(hours=1)


@pytest.fixture(autouse=True)
def whatsapp_on(monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())


def _setup(db, user):
    channel = WaChannel(tenant_id=user.tenant_id, provider="SIMULATOR", phone_number_id=uuid.uuid4().hex, enabled=True)
    lead = Lead(tenant_id=user.tenant_id, first_name="Ana", phone="+528110000001", stage=LeadStage.NEW)
    db.add_all([channel, lead])
    db.flush()
    contact = WaContact(tenant_id=user.tenant_id, channel_id=channel.id, phone=lead.phone, lead_id=lead.id, mode="HUMAN")
    db.add(contact)
    db.commit()
    return lead, contact


def _say(db, contact, sender, minute, status=None):
    inbound = sender == "CONTACT"
    db.add(WaMessage(tenant_id=contact.tenant_id, channel_id=contact.channel_id, contact_id=contact.id, direction="IN" if inbound else "OUT",
                     sender=sender, kind="text", body={"text": "hola"}, status=status or ("DONE" if inbound else "SENT"),
                     created_at=T0 + timedelta(minutes=minute)))
    db.commit()


def _seen(client, headers, lead):
    card = next(x for x in client.get("/api/v1/crm/leads", headers=headers).json() if x["id"] == str(lead.id))
    alerts = client.get("/api/v1/dashboard/summary", headers=headers).json()["waiting_advisor"]
    assert card["waiting_advisor"] == (str(lead.id) in [a["lead_id"] for a in alerts])
    return card["waiting_advisor"]


def test_espera_asesor_hasta_que_alguien_del_salon_contesta_o_devuelve_al_bot(client, db, make_user):
    user, headers = make_user()
    lead, contact = _setup(db, user)
    _say(db, contact, "CONTACT", 0)
    _say(db, contact, "BOT", 1)  # el "te comunico con un asesor" del bot no es una respuesta del salón
    assert _seen(client, headers, lead) is True
    _say(db, contact, "AGENT", 2, status="FAILED")
    assert _seen(client, headers, lead) is True
    _say(db, contact, "AGENT", 3)
    assert _seen(client, headers, lead) is False
    _say(db, contact, "CONTACT", 4)
    assert _seen(client, headers, lead) is True
    assert client.post(f"/api/v1/whatsapp/leads/{lead.id}/conversation/mode", headers=headers, json={"mode": "BOT"}).status_code == 200
    assert _seen(client, headers, lead) is False


def test_no_avisa_a_otro_salon_ni_sin_el_modulo_de_whatsapp(client, db, make_user):
    user, headers = make_user()
    _, contact = _setup(db, user)
    _say(db, contact, "CONTACT", 0)
    _, other = make_user()
    assert client.get("/api/v1/dashboard/summary", headers=other).json()["waiting_advisor"] == []
    db.get(Tenant, user.tenant_id).modules = []
    db.commit()
    assert client.get("/api/v1/dashboard/summary", headers=headers).json()["waiting_advisor"] == []
