"""Fase 3 · Sprint 9 en el core-api (PLAN_FASE3 §1-§2, P-38/P-39/P-40): rutas internas firmadas para el broker,
simulador (mismo webhook firmado), panel de Meta por tenant y cola de fallidos."""
import hashlib
import hmac
import json
import time
import uuid
from decimal import Decimal

import pytest

from app import ai, modules
from app.models import (AiJob, AiJobKind, AiJobStatus, AiProvider, CatalogCategory, ChargeUnit, DecorationCatalog, Location,
                        Tenant, User, UserRole, WaChannel, WaContact, WaMessage)
from app.routers import whatsapp
from app.security import create_token, hash_password


def internal(client, path, **body):
    raw = json.dumps({"exp": int(time.time()) + 60, **body}).encode()
    return client.post(f"/api/v1/internal/whatsapp/{path}", content=raw, headers={"X-Signature": ai.sign(raw)})


@pytest.fixture
def whatsapp_on(monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())  # Sprint 9: el módulo comercial se prueba encendido
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", True)


def test_autorizar_envio_registra_consumo_y_respeta_el_limite(client, make_user, db, whatsapp_on):
    user, _ = make_user()
    tenant = db.get(Tenant, user.tenant_id)
    tenant.max_whatsapp_month = 2
    db.commit()
    tid = str(tenant.id)
    assert internal(client, "authorize-send", tenant_id=tid, kind="COMMERCIAL").status_code == 200
    assert internal(client, "authorize-send", tenant_id=tid, kind="COMMERCIAL").status_code == 200
    r = internal(client, "authorize-send", tenant_id=tid, kind="COMMERCIAL")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "QUOTA_EXCEEDED"


def test_autorizar_envio_sin_modulo_o_sin_firma(client, make_user, db, monkeypatch):
    user, _ = make_user()
    tenant = db.get(Tenant, user.tenant_id)
    tenant.modules = ["AMBIENTACION_IA"]
    db.commit()
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    r = internal(client, "authorize-send", tenant_id=str(tenant.id), kind="COMMERCIAL")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "MODULE_NOT_ENABLED"
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(tenant.id), "kind": "COMMERCIAL"}).encode()
    assert client.post("/api/v1/internal/whatsapp/authorize-send", content=raw, headers={"X-Signature": "0" * 64}).status_code == 401
    old = json.dumps({"exp": int(time.time()) - 1, "tenant_id": str(tenant.id), "kind": "COMMERCIAL"}).encode()
    r = client.post("/api/v1/internal/whatsapp/authorize-send", content=old, headers={"X-Signature": ai.sign(old)})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "EXPIRED")


def test_conocimiento_del_tenant_sin_precios_ni_datos_ajenos(client, make_user, db):
    user, _ = make_user()
    other, _ = make_user()
    for tid, name in ((user.tenant_id, "Silla Crossback"), (other.tenant_id, "Silla Ajena")):
        db.add(DecorationCatalog(tenant_id=tid, category=CatalogCategory.SILLERIA_MOBILIARIO, item_name=name, unit_price=Decimal("123.45"),
                                 sku=f"S-{name[-4:]}", charge_unit=ChargeUnit.POR_PIEZA))
    db.add(Location(tenant_id=user.tenant_id, name="Salón Gran Imperial", address="Av. Ricardo Margáin 450, San Pedro, N.L.", banquet_capacity=300))
    db.commit()
    docs = internal(client, "knowledge", tenant_id=str(user.tenant_id)).json()["docs"]
    text = " ".join(d["text"] for d in docs)
    assert "Silla Crossback" in text and "Silla Ajena" not in text and "Margáin 450" in text and "300 personas" in text
    assert "123.45" not in text  # guardarrail 2: las cifras solo salen del motor
    assert {d["source_type"] for d in docs} == {"CATALOGO", "RECINTO", "REGLAS"}
    assert "N.L.." not in text and ".." not in text.replace("...", "")  # una sola puntuación final
    assert "anticipo del 30 %" in text  # sin "30.00 %"


def test_gpu_ocupada_con_un_render_local_en_cola(client, make_user, db):
    user, _ = make_user()
    assert internal(client, "gpu").json() == {"busy": False}
    db.add(AiJob(tenant_id=user.tenant_id, kind=AiJobKind.RENDER_PREVIEW, provider=AiProvider.LOCAL, status=AiJobStatus.RUNNING, payload={}))
    db.commit()
    assert internal(client, "gpu").json() == {"busy": True}


def test_gpu_ocupada_con_un_render_largo_y_uno_en_cola(client, make_user, db):
    """PLAN §5 · S9-6: un render local dura unos 34 min (AVANCE); sigue ocupando la GPU mientras su trabajo viva en la cola."""
    from datetime import timedelta
    from app import clock
    user, _ = make_user()
    now = clock.now_utc()

    def job(st, ago):
        return AiJob(tenant_id=user.tenant_id, kind=AiJobKind.RENDER_HIGH, provider=AiProvider.LOCAL, status=st, payload={}, created_at=now - ago)

    db.add_all([job(AiJobStatus.RUNNING, timedelta(minutes=35)), job(AiJobStatus.QUEUED, timedelta(minutes=20))])
    db.commit()
    assert internal(client, "gpu").json() == {"busy": True}
    db.query(AiJob).delete()
    # lo que ya terminó, va a la nube o venció en la cola (ai-pipeline lo rechaza por `exp`) no ocupa la GPU local
    db.add_all([job(AiJobStatus.DONE, timedelta(minutes=1)), job(AiJobStatus.FAILED, timedelta(minutes=1)),
                job(AiJobStatus.QUEUED, timedelta(seconds=ai.JOB_TTL_SECONDS + 60)),
                AiJob(tenant_id=user.tenant_id, kind=AiJobKind.RENDER_HIGH, provider=AiProvider.CLOUD_RUNPOD, status=AiJobStatus.RUNNING, payload={})])
    db.commit()
    assert internal(client, "gpu").json() == {"busy": False}


def test_simulador_apagado_responde_404(client, make_user, monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    _, headers = make_user()
    assert client.get("/api/v1/whatsapp/simulator/messages?phone=8112345678", headers=headers).status_code == 404


def test_simulador_firma_con_el_secreto_del_canal_y_va_al_mismo_webhook(client, make_user, db, whatsapp_on, monkeypatch):
    user, headers = make_user()
    sent = {}

    class Ok:
        status_code = 200

    def fake_post(url, content, headers, timeout):
        sent.update(url=url, raw=content, sig=headers["X-Hub-Signature-256"])
        return Ok()

    monkeypatch.setattr(whatsapp.httpx, "post", fake_post)
    r = client.post("/api/v1/whatsapp/simulator/messages", json={"phone": "81 1234 5678", "text": "Hola"}, headers=headers)
    assert r.status_code == 200 and sent["url"].endswith("/api/v1/webhooks/whatsapp")
    channel = db.query(WaChannel).filter_by(tenant_id=user.tenant_id, provider="SIMULATOR").one()
    secret = ai.decrypt(channel.credentials_encrypted)["app_secret"]
    assert hmac.compare_digest(sent["sig"], "sha256=" + hmac.new(secret.encode(), sent["raw"], hashlib.sha256).hexdigest())
    value = json.loads(sent["raw"])["entry"][0]["changes"][0]["value"]
    assert value["metadata"]["phone_number_id"] == channel.phone_number_id and value["messages"][0]["text"]["body"] == "Hola"
    assert value["messages"][0]["from"] == "528112345678"
    assert client.post("/api/v1/whatsapp/simulator/messages", json={"phone": "123", "text": "x"}, headers=headers).status_code == 422


def test_simulador_lee_solo_la_conversacion_del_tenant(client, make_user, db, whatsapp_on):
    user, headers = make_user()
    channel = whatsapp.simulator_channel(db, user.tenant_id)
    contact = WaContact(tenant_id=user.tenant_id, channel_id=channel.id, phone="+528112345678")
    db.add(contact)
    db.flush()
    db.add(WaMessage(tenant_id=user.tenant_id, channel_id=channel.id, contact_id=contact.id, direction="IN", sender="CONTACT", kind="text",
                     body={"text": "Hola"}, status="DONE"))
    db.commit()
    got = client.get("/api/v1/whatsapp/simulator/messages?phone=8112345678", headers=headers).json()
    assert [m["body"]["text"] for m in got["messages"]] == ["Hola"]
    _, ajeno = make_user()
    assert client.get("/api/v1/whatsapp/simulator/messages?phone=8112345678", headers=ajeno).json()["messages"] == []


@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER,
             password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u, mfa=True)}"}


CREDS = {"phone_number_id": "1234567890123", "waba_id": "9876543210", "access_token": "EAAG_TOKEN_COMPLETO_0123456789",
         "app_secret": "secreto-de-la-app-meta-0123", "verify_token": "verificacion-0123456789"}


def test_credenciales_de_meta_cifradas_y_activas_solo_tras_probar(client, make_user, db, owner, monkeypatch):
    user, _ = make_user()
    base = f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp"
    r = client.put(base, json=CREDS, headers=owner)
    assert r.status_code == 200 and not r.json()["enabled"]
    assert all(CREDS[k] not in r.text for k in ("access_token", "app_secret", "verify_token"))
    assert r.json()["credentials_hint"] == "token …6789 · número …0123"
    channel = db.get(WaChannel, uuid.UUID(r.json()["id"]))
    assert CREDS["access_token"] not in channel.credentials_encrypted

    class Resp:
        status_code, headers = 200, {"content-type": "application/json"}

        def json(self):
            return {"ok": True, "detail": "Número verificado · 7 plantillas"}

    monkeypatch.setattr(whatsapp, "_signed_post", lambda path, payload, timeout=30: Resp())
    t = client.post(f"{base}/{r.json()['id']}/test", headers=owner).json()
    assert t["enabled"] and t["last_test_ok"]
    _, ajeno = make_user()
    assert client.get(base, headers=ajeno).status_code == 403  # solo el dueño de la plataforma


def test_credenciales_de_meta_nunca_completas_en_ninguna_respuesta(client, make_user, db, owner, monkeypatch):
    """PLAN §10 Sprint 9 (S9-5): ni la validación (422) repite lo que se mandó. phone_number_id y waba_id quedan fuera:
    si cuentan como credencial está pendiente de MrM (DECISIONES)."""
    user, _ = make_user()
    base = f"/api/v1/platform/tenants/{user.tenant_id}/whatsapp"
    short_secret, long_token = "secreto15-corto", "EAAG" + "t" * 1000
    seen = [client.put(base, json={**CREDS, "app_secret": short_secret}, headers=owner),
            client.put(base, json={**CREDS, "access_token": long_token}, headers=owner)]
    assert [r.status_code for r in seen] == [422, 422]
    put = client.put(base, json=CREDS, headers=owner)

    class Resp:
        status_code, headers = 200, {"content-type": "application/json"}

        def json(self):
            return {"ok": False, "detail": "Meta respondió 401"}

    monkeypatch.setattr(whatsapp, "_signed_post", lambda path, payload, timeout=30: Resp())
    seen += [put, client.post(f"{base}/{put.json()['id']}/test", headers=owner), client.get(base, headers=owner),
             client.get("/api/v1/platform/whatsapp/dead-letters", headers=owner)]
    for secret in (short_secret, long_token, CREDS["access_token"], CREDS["app_secret"], CREDS["verify_token"]):
        assert [r.request.url.path for r in seen if secret in r.text] == []


def test_cola_de_fallidos_con_telefono_enmascarado(client, make_user, db, owner):
    user, _ = make_user()
    channel = whatsapp.simulator_channel(db, user.tenant_id)
    contact = WaContact(tenant_id=user.tenant_id, channel_id=channel.id, phone="+528112345678")
    db.add(contact)
    db.flush()
    db.add(WaMessage(tenant_id=user.tenant_id, channel_id=channel.id, contact_id=contact.id, direction="IN", sender="CONTACT", kind="text",
                     body={"text": "x"}, status="DEAD", attempts=5, last_error="LLM caído"))
    db.commit()
    rows = client.get("/api/v1/platform/whatsapp/dead-letters", headers=owner).json()
    assert rows[0]["attempts"] == 5 and rows[0]["phone"] == "+528…78" and "8112345678" not in json.dumps(rows)
