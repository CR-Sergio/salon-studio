"""A05/A06: el render y la cotización van al contacto de la conversación del lead, no al teléfono actual del lead (mismo criterio que A03, Operativo §2.1)."""
import httpx
import pytest

from app import modules
from app.clock import now_utc
from app.models import AIRenderCache, Lead, Quotation, QuotationStatus, UserRole, WaContact
from app.routers import whatsapp, whatsapp_portal

PHONE_A = "+525510000201"
PHONE_B = "+525510000202"
PHONE_NUEVO = "+525510000203"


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
    tid = admin.tenant_id
    channel = whatsapp.simulator_channel(db, tid)
    lead_a = Lead(tenant_id=tid, first_name="Ana", phone=PHONE_A)
    lead_b = Lead(tenant_id=tid, first_name="Beto", phone=PHONE_B)
    db.add_all([lead_a, lead_b])
    db.flush()
    db.add_all([WaContact(tenant_id=tid, channel_id=channel.id, phone=PHONE_A, lead_id=lead_a.id, last_inbound_at=now_utc()),
                WaContact(tenant_id=tid, channel_id=channel.id, phone=PHONE_B, lead_id=lead_b.id, last_inbound_at=now_utc())])
    quotation = Quotation(tenant_id=tid, lead_id=lead_a.id, quote_number="COT-0001", status=QuotationStatus.SENT)
    render = AIRenderCache(selected_items_json={}, rendered_image_url="s3://salon-fotos/renders/listo.jpg", tenant_id=tid, cache_key="k",
                           lighting_preset="WARM", status="DONE")
    db.add_all([quotation, render])
    db.commit()
    return {"h": h, "jobs": jobs, "lead": lead_a, "quotation": quotation, "render": render}


def _edit_phone(client, env, phone):
    assert client.patch(f"/api/v1/crm/leads/{env['lead'].id}", json={"phone": phone}, headers=env["h"]).status_code == 200


def test_pdf_va_al_contacto_de_la_conversacion_aunque_se_edite_el_telefono_del_lead(client, env):
    _edit_phone(client, env, PHONE_B)
    assert client.post(f"/api/v1/whatsapp/quotations/{env['quotation'].id}/send", headers=env["h"]).status_code == 200
    assert [j["phone"] for j in env["jobs"]] == [PHONE_A]


def test_render_va_al_contacto_de_la_conversacion_aunque_se_edite_el_telefono_del_lead(client, env):
    _edit_phone(client, env, PHONE_B)
    r = client.post(f"/api/v1/whatsapp/renders/{env['render'].id}/send", json={"lead_id": str(env["lead"].id)}, headers=env["h"])
    assert r.status_code == 200
    assert [j["phone"] for j in env["jobs"]] == [PHONE_A]


def test_sin_conversacion_sigue_yendo_al_telefono_del_lead(client, env, db):
    for contact in db.query(WaContact).filter(WaContact.lead_id == env["lead"].id):
        db.delete(contact)
    db.commit()
    _edit_phone(client, env, PHONE_NUEVO)
    assert client.post(f"/api/v1/whatsapp/quotations/{env['quotation'].id}/send", headers=env["h"]).status_code == 200
    r = client.post(f"/api/v1/whatsapp/renders/{env['render'].id}/send", json={"lead_id": str(env["lead"].id)}, headers=env["h"])
    assert r.status_code == 200
    assert [j["phone"] for j in env["jobs"]] == [PHONE_NUEVO, PHONE_NUEVO]
