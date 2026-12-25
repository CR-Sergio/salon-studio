"""#137 · P-39 y vigilancia de arreglos de la ronda 7: claves del panel, compresión, avisos y SKU por empresa."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import modules
from app.main import app
from app.models import Lead, LeadStage, UserRole, WaChannel, WaContact, WaMessage
from app.routers import whatsapp
from app.waiting import waiting_leads
from tests.test_ai_admin import API_KEY, P, config_rows, owner  # noqa: F401
from tests.test_whatsapp_core import CREDS

NUL_KEY = API_KEY + "\x00"
PHONE = "+528110000001"


@pytest.mark.parametrize("url, body", [
    (f"{P}/llm/cloud", {"url": "https://llm.example/v1", "model": "qwen", "api_key": NUL_KEY}),
    (f"{P}/providers/CLOUD_RUNPOD/credentials", {"api_key": NUL_KEY, "endpoint_id": "abc123"}),
    *[("whatsapp", {**CREDS, field: "a" * 24 + "\x00"}) for field in ("access_token", "app_secret", "verify_token")],
])
def test_una_clave_con_caracter_nulo_da_422(make_user, owner, url, body):  # noqa: F811
    user, _ = make_user()
    if url == "whatsapp":
        url = f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp"
    r = TestClient(app, raise_server_exceptions=False).put(url, json=body, headers=owner)
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("old_ok", [True, False])
def test_probar_las_claves_viejas_no_activa_las_nuevas(client, make_user, owner, monkeypatch, old_ok):  # noqa: F811
    user, _ = make_user()
    base = f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp"
    channel_id = client.put(base, json=CREDS, headers=owner).json()["id"]

    class Broker:
        status_code, headers = 200, {"content-type": "application/json"}

        def json(self):
            return {"ok": old_ok, "detail": "resultado de las claves viejas"}

    def change_keys_meanwhile(*args, **kwargs):
        assert client.put(base, json={**CREDS, "access_token": "token-nuevo-" * 3}, headers=owner).status_code == 200
        return Broker()

    monkeypatch.setattr(whatsapp, "_signed_post", change_keys_meanwhile)
    r = client.post(f"{base}/{channel_id}/test", headers=owner)
    assert r.status_code == 409, r.text
    saved = client.get(base, headers=owner).json()[0]
    assert (saved["enabled"], saved["last_test_ok"], saved["last_test_detail"]) == (False, None, None)


def test_solo_la_puerta_se_comprime(client, make_user):
    user, headers = make_user(UserRole.ADMIN)
    gzip = {"Accept-Encoding": "gzip"}
    login = client.post("/api/v1/auth/login", json={"email": user.email, "password": "secreto123"},
                        headers={**gzip, "X-Client-Type": "native"})
    for r in (login, client.get("/api/v1/auth/me", headers={**headers, **gzip}), client.get("/openapi.json", headers=gzip)):
        assert r.status_code == 200 and "content-encoding" not in r.headers, r.url


def test_el_mismo_telefono_en_dos_empresas_no_cruza_el_aviso(client, make_user, db, monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    (a, ha), (b, hb) = make_user(), make_user()
    leads = {}
    for user in (a, b):
        channel = WaChannel(tenant_id=user.tenant_id, provider="SIMULATOR", phone_number_id=uuid.uuid4().hex, enabled=True)
        leads[user] = Lead(tenant_id=user.tenant_id, first_name="L", phone=PHONE, stage=LeadStage.NEW)
        db.add_all([channel, leads[user]])
        db.flush()
        if user is a:  # solo en la empresa A escribió el cliente
            contact = WaContact(tenant_id=a.tenant_id, channel_id=channel.id, phone=PHONE, mode="HUMAN")
            db.add(contact)
            db.flush()
            db.add(WaMessage(tenant_id=a.tenant_id, channel_id=channel.id, contact_id=contact.id, direction="IN",
                             sender="CONTACT", kind="text", body={"text": "x"}, status="DONE"))
    db.commit()
    for user, headers, expected in ((a, ha, [leads[a].id]), (b, hb, [])):
        assert db.scalars(waiting_leads(db, user.tenant_id)).all() == expected
        summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert len(summary["waiting_advisor"]) == len(expected)


def test_el_aviso_de_sku_repetido_no_nombra_conceptos_de_otra_empresa(client, make_user, owner, db):  # noqa: F811
    a, b = make_user()[0], make_user()[0]

    def save(user, *items):
        rows = [{"category": "BANQUETE", "item_name": name, "sku": sku, "charge_unit": "POR_PERSONA", "unit_price": "1"}
                for sku, name in items]
        return client.patch(f"/api/v1/platform/tenants/{user.tenant_id}/config", headers=owner, json={"catalog": rows})

    assert save(a, ("AJENO", "Concepto de la empresa A")).status_code == 200
    assert save(b, ("PROPIO", "Concepto de la empresa B")).status_code == 200
    r = save(b, ("AJENO", "Nuevo de B"), ("PROPIO", "Repetido de B"))
    assert r.status_code == 409, r.text
    assert (r.json()["used_by"], r.json()["loc"]) == ("Concepto de la empresa B", ["body", "catalog", 1, "sku"])
