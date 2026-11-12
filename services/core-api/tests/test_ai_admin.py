"""Procesamiento IA: proveedores intercambiables, credenciales cifradas, prueba de conexión, cambio en caliente,
respaldo, forzado por tenant, métricas e historial (DEC 06/11/2026, P-22)."""
import json

import pytest
from sqlalchemy import select

from app import ai
from app.models import AiJob, AiJobKind, AiJobStatus, AiProvider, AiProviderConfig, Tenant, User, UserRole
from app.routers.ai_admin import percentile
from app.security import create_token, hash_password
from tests.conftest import callback

API_KEY = "rpa_SECRETO_COMPLETO_0123456789ABCDEF"
P = "/api/v1/platform/ai"


@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER, password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u, mfa=True)}"}  # DEC 12/11/2026: panel con TOTP


@pytest.fixture(autouse=True)
def config_rows(db):
    """Las filas de configuración existen antes de que la API y la prueba las toquen (no bloquearse entre sesiones)."""
    ai.get_settings(db)
    for p in AiProvider:
        ai.get_config(db, p)
    db.commit()


def pass_test(client, owner, queue, provider="CLOUD_RUNPOD"):
    job = client.post(f"{P}/providers/{provider}/test", headers=owner).json()
    version = queue[-1]["payload"]["credentials_version"]
    callback(client, job["id"], status="DONE", provider_used=provider, duration_ms=850,
             result={"gpu": "NVIDIA L40S", "vram_mb": 46068, "credentials_version": version})
    return job


def set_creds(client, owner):
    return client.put(f"{P}/providers/CLOUD_RUNPOD/credentials", json={"api_key": API_KEY, "endpoint_id": "abc123xyz"}, headers=owner)


def test_credenciales_cifradas_y_nunca_completas(client, owner, queue, db):
    r = set_creds(client, owner)
    assert r.status_code == 200 and API_KEY not in r.text and r.json()["credentials_hint"] == "llave …CDEF · endpoint abc123xyz"
    stored = db.scalar(select(AiProviderConfig.credentials_encrypted).where(AiProviderConfig.provider == AiProvider.CLOUD_RUNPOD))
    assert API_KEY not in stored and ai.decrypt(stored)["api_key"] == API_KEY  # cifrada en reposo
    pass_test(client, owner, queue)
    for url in (P, f"{P}/jobs/{queue[-1]['job_id']}"):
        assert API_KEY not in client.get(url, headers=owner).text, url
    # tampoco viaja en claro por la cola: va cifrada y solo ai-pipeline la descifra
    entry = queue[-1]["provider"]
    assert API_KEY not in json.dumps(entry) and ai.decrypt(entry["credentials"])["api_key"] == API_KEY


def test_callback_ligado_al_trabajo_y_sin_repeticiones(client, owner, queue):
    set_creds(client, owner)
    a = client.post(f"{P}/providers/CLOUD_RUNPOD/test", headers=owner).json()
    b = client.post(f"{P}/providers/LOCAL/test", headers=owner).json()
    raw = json.dumps({"job_id": b["id"], "status": "DONE", "result": {"credentials_version": 99}}).encode()
    r = client.post(f"/api/v1/internal/ai-jobs/{a['id']}/result", content=raw, headers={"X-Signature": ai.sign(raw)})
    assert r.status_code == 400  # una firma válida de otro trabajo no sirve
    assert callback(client, a["id"], status="FAILED", error="x").status_code == 200
    assert callback(client, a["id"], status="DONE", result={}).status_code == 409  # ya terminó
    overview = client.get(P, headers=owner).json()
    assert next(p for p in overview["providers"] if p["name"] == "CLOUD_RUNPOD")["tested"] is False


def test_no_se_activa_un_proveedor_sin_prueba(client, owner, queue):
    set_creds(client, owner)
    r = client.put(f"{P}/active", json={"provider": "CLOUD_RUNPOD"}, headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "PROVIDER_NOT_TESTED"
    job = client.post(f"{P}/providers/CLOUD_RUNPOD/test", headers=owner).json()
    callback(client, job["id"], status="FAILED", error="401 Unauthorized de RunPod")
    assert client.put(f"{P}/active", json={"provider": "CLOUD_RUNPOD"}, headers=owner).status_code == 409  # la prueba falló
    pass_test(client, owner, queue)
    assert client.put(f"{P}/active", json={"provider": "CLOUD_RUNPOD"}, headers=owner).json() == {"active_provider": "CLOUD_RUNPOD"}
    # cambiar las credenciales invalida la prueba
    set_creds(client, owner)
    overview = client.get(P, headers=owner).json()
    assert next(p for p in overview["providers"] if p["name"] == "CLOUD_RUNPOD")["tested"] is False
    assert [h["scope"] for h in overview["history"]][:2] == ["CREDENTIALS:CLOUD_RUNPOD", "GLOBAL"]
    assert overview["history"][1] | {"at": None} == {"at": None, "user": "Dueño", "scope": "GLOBAL", "from": "LOCAL", "to": "CLOUD_RUNPOD"}


def test_cambio_en_caliente(client, owner, queue, db, make_user):
    """El trabajo en curso termina en su proveedor; el siguiente usa el nuevo."""
    user, _ = make_user()
    pass_test(client, owner, queue, "LOCAL")
    set_creds(client, owner)
    pass_test(client, owner, queue)
    a = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    client.put(f"{P}/active", json={"provider": "CLOUD_RUNPOD"}, headers=owner)
    b = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert [m["provider"]["name"] for m in queue[-2:]] == ["LOCAL", "CLOUD_RUNPOD"]
    callback(client, a.id, status="DONE", provider_used="LOCAL", duration_ms=9000, result={})
    db.expire_all()
    assert (db.get(AiJob, a.id).provider_used, db.get(AiJob, b.id).provider) == (AiProvider.LOCAL, AiProvider.CLOUD_RUNPOD)
    # capa 3: el mensaje lleva los módulos del tenant para que ai-pipeline los vuelva a revisar
    assert "AMBIENTACION_IA" in queue[-1]["modules"] and queue[-1]["scope"] == "TENANT"


def test_respaldo_automatico(client, owner, queue, db, make_user):
    user, _ = make_user()
    a = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert queue[-1]["fallback"] is None  # apagado por defecto
    client.put(f"{P}/fallback", json={"enabled": True}, headers=owner)
    ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert queue[-1]["fallback"] is None  # la nube aún no pasa su prueba
    set_creds(client, owner)
    pass_test(client, owner, queue)
    job = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert queue[-1]["fallback"]["name"] == "CLOUD_RUNPOD"
    # ai-pipeline reporta que el activo falló y lo hizo el respaldo
    callback(client, job.id, status="DONE", provider_used="CLOUD_RUNPOD", duration_ms=2100, result={"fallback_used": True})
    db.expire_all()
    assert (db.get(AiJob, job.id).provider, db.get(AiJob, job.id).provider_used) == (AiProvider.LOCAL, AiProvider.CLOUD_RUNPOD)
    assert a.provider == AiProvider.LOCAL


def test_proveedor_forzado_por_tenant(client, owner, queue, db, make_user):
    user, _ = make_user()
    url = f"/api/v1/platform/tenants/{user.tenant_id}"
    assert client.patch(url, json={"ai_provider_override": "CLOUD_RUNPOD"}, headers=owner).status_code == 409  # sin prueba
    set_creds(client, owner)
    pass_test(client, owner, queue)
    assert client.patch(url, json={"ai_provider_override": "CLOUD_RUNPOD"}, headers=owner).json()["ai_provider_override"] == "CLOUD_RUNPOD"
    ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert queue[-1]["provider"]["name"] == "CLOUD_RUNPOD"  # el global sigue siendo LOCAL
    other, _ = make_user()
    ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=other.tenant_id)
    db.commit()
    assert queue[-1]["provider"]["name"] == "LOCAL"
    client.patch(url, json={"ai_provider_override": None}, headers=owner)
    db.expire_all()
    assert db.get(Tenant, user.tenant_id).ai_provider_override is None


def test_solo_el_platform_owner(client, make_user):
    _, h_admin = make_user(role=UserRole.ADMIN)
    assert client.get(P, headers=h_admin).status_code == 403
    assert client.put(f"{P}/active", json={"provider": "LOCAL"}, headers=h_admin).status_code == 403
    assert client.put(f"{P}/providers/CLOUD_RUNPOD/credentials", json={"api_key": API_KEY, "endpoint_id": "x1y"}, headers=h_admin).status_code == 403


def test_firma_y_metricas(client, owner, queue, db, make_user):
    user, _ = make_user()
    raw = json.dumps({"status": "DONE"}).encode()
    job = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    db.commit()
    assert client.post(f"/api/v1/internal/ai-jobs/{job.id}/result", content=raw, headers={"X-Signature": "falsa"}).status_code == 401
    for ms in (1000, 2000, 3000, 4000, 9000):
        j = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
        db.commit()
        callback(client, j.id, status="DONE", provider_used="LOCAL", duration_ms=ms, result={})
    m = next(x for x in client.get(P, headers=owner).json()["metrics"] if x["kind"] == "PREPROCESS")
    assert (m["provider"], m["count"], m["avg_ms"], m["p50_ms"], m["p95_ms"]) == ("LOCAL", 5, 3800, 3000, 9000)
    assert percentile([], 95) is None
    assert (percentile(list(range(1, 101)), 95), percentile([5], 95)) == (95, 5)  # rango más cercano: ceil(p·n)


def test_cola_caida_marca_el_trabajo(monkeypatch, db, make_user):
    user, _ = make_user()

    def down(_):
        raise ConnectionError("redis no responde")

    monkeypatch.setattr(ai, "push", down)
    job = ai.submit(db, AiJobKind.PREPROCESS, {}, tenant_id=user.tenant_id)
    assert job.status == AiJobStatus.FAILED and "cola" in job.error


def test_estado_sin_ai_pipeline(client, owner, monkeypatch):
    import app.routers.ai_admin as admin

    monkeypatch.setattr(admin, "AI_PIPELINE_URL", "http://127.0.0.1:9")  # nada escucha ahí
    r = client.get(f"{P}/status", headers=owner).json()
    assert [p["online"] for p in r["providers"]] == [False, False]
