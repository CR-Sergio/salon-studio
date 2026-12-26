"""Issue #110: claves de IA y WhatsApp (DEC 06/11/2026 y P-39: probar la conexión antes de activar)."""
from sqlalchemy import select

from app import ai
from app.models import AiProvider, AiProviderConfig, Tenant, UserRole, WaChannel
from app.routers import whatsapp
from tests.conftest import callback
from tests.test_ai_admin import API_KEY, P, config_rows, owner, pass_test, set_creds  # noqa: F401
from tests.test_whatsapp_core import CREDS

SPACED = {k: f"  {v}\t\n" for k, v in CREDS.items()}


def test_las_claves_se_guardan_sin_espacios_en_las_orillas(client, make_user, owner, db):  # noqa: F811
    user, _ = make_user(role=UserRole.ADMIN)
    r = client.put(f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp", json=SPACED, headers=owner)
    assert r.status_code == 200, r.text
    channel = db.scalar(select(WaChannel))
    saved = {"phone_number_id": channel.phone_number_id, "waba_id": channel.waba_id, **ai.decrypt(channel.credentials_encrypted)}
    assert saved == CREDS

    client.put(f"{P}/providers/CLOUD_RUNPOD/credentials", json={"api_key": f" {API_KEY} ", "endpoint_id": " abc123xyz "}, headers=owner)
    stored = db.scalar(select(AiProviderConfig.credentials_encrypted).where(AiProviderConfig.provider == AiProvider.CLOUD_RUNPOD))
    assert ai.decrypt(stored) == {"api_key": API_KEY, "endpoint_id": "abc123xyz"}

    llm = {"url": " https://llm.example/v1 ", "model": " qwen ", "api_key": f" {API_KEY}\n"}
    r = client.put(f"{P}/llm/cloud", json=llm, headers=owner)
    assert r.status_code == 200, r.text
    assert (r.json()["cloud_url"], r.json()["cloud_model"]) == ("https://llm.example/v1", "qwen")
    assert ai.decrypt(ai.get_settings(db).llm_credentials_encrypted) == {"api_key": API_KEY}


def test_cambiar_la_llave_de_runpod_en_uso_regresa_a_local(client, owner, queue, make_user, db):  # noqa: F811
    user, _ = make_user()
    set_creds(client, owner)
    pass_test(client, owner, queue)
    client.put(f"{P}/active", json={"provider": "CLOUD_RUNPOD"}, headers=owner)
    client.patch(f"/api/v1/platform/tenants/{user.tenant_id}", json={"ai_provider_override": "CLOUD_RUNPOD"}, headers=owner)

    client.put(f"{P}/providers/CLOUD_RUNPOD/credentials", json={"api_key": "llave-nueva-sin-probar-000000", "endpoint_id": "otro"}, headers=owner)

    overview = client.get(P, headers=owner).json()
    runpod = next(p for p in overview["providers"] if p["name"] == "CLOUD_RUNPOD")
    assert overview["active_provider"] == "LOCAL"
    db.expire_all()
    assert db.get(Tenant, user.tenant_id).ai_provider_override is None
    assert runpod["tested"] is False and runpod["last_test"] == {"at": None, "ok": None, "detail": None}
    changes = {(h["scope"], h["from"], h["to"]) for h in overview["history"]}
    assert ("CREDENTIALS:CLOUD_RUNPOD", "CLOUD_RUNPOD", "actualizadas: vuelve a LOCAL") in changes
    assert (f"TENANT:{db.get(Tenant, user.tenant_id).name}", "CLOUD_RUNPOD", "GLOBAL") in changes


def test_una_prueba_fallida_no_apaga_un_numero_que_ya_atendia(client, make_user, owner, monkeypatch):  # noqa: F811
    user, _ = make_user()
    base = f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp"
    channel_id = client.put(base, json=CREDS, headers=owner).json()["id"]
    answer = {}

    class Broker:
        status_code, headers = 200, {"content-type": "application/json"}

        def json(self):
            return answer

    monkeypatch.setattr(whatsapp, "_signed_post", lambda *a, **k: Broker())
    test = f"{base}/{channel_id}/test"
    answer.update(ok=False, detail="Token inválido")
    assert client.post(test, headers=owner).json()["enabled"] is False  # sin prueba correcta no se activa
    answer.update(ok=True, detail="Número verificado")
    assert client.post(test, headers=owner).json()["enabled"] is True
    answer.update(ok=False, detail="No se pudo conectar con Meta (ConnectTimeout)")
    after = client.post(test, headers=owner).json()
    assert (after["enabled"], after["last_test_ok"]) == (True, False)
    assert client.put(base, json=CREDS, headers=owner).json()["enabled"] is False  # claves nuevas: hay que probar
