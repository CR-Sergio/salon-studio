"""Módulos contratables, PLATFORM_OWNER, límites y consumo · DEC 06/11/2026."""
import pytest
from sqlalchemy.exc import IntegrityError

from app import modules
from app.models import Tenant, UsageKind, User, UserRole
from app.security import create_token, hash_password

RENDER = {"location_photo_id": "00000000-0000-0000-0000-000000000000", "selected_decoration_ids": [], "lighting_preset": "WARM"}


@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER, password_hash=hash_password("x" * 10))
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u)}"}


def _tenant(db, **kw):
    t = Tenant(name="Salón sin plan", **kw)
    db.add(t)
    db.commit()
    return t


def test_me_devuelve_los_modulos_del_plan(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)
    me = client.get("/api/v1/me", headers=h).json()
    assert me["tenant"]["contracted_modules"] == modules.ALL_MODULES
    # las Fases 3-4 están apagadas en este entorno (funciones en desarrollo): no se ofrecen aunque estén contratadas
    assert me["tenant"]["modules"] == ["CORE", "AMBIENTACION_IA"]
    assert client.get("/api/v1/auth/me", headers=h).json() == me


def test_mismo_endpoint_con_modulo_activo_e_inactivo(client, make_user, db):
    _, h_con = make_user()
    _, h_sin = make_user(tenant=_tenant(db))  # sin módulos: solo CORE
    assert client.post("/api/v1/ai/render-decoration", json=RENDER, headers=h_con).status_code == 501  # pasa la protección
    for url, body in (("/api/v1/ai/render-decoration", RENDER), ("/api/v1/locations/00000000-0000-0000-0000-000000000000/photos", None)):
        r = client.post(url, json=body, headers=h_sin)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "MODULE_NOT_ENABLED", url
    # CORE sigue funcionando sin el módulo de IA (degradación limpia)
    assert client.get("/api/v1/crm/leads", headers=h_sin).status_code == 200


def test_funcion_en_desarrollo_se_bloquea_aunque_este_contratada(client, make_user, monkeypatch):
    _, h = make_user()
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"AMBIENTACION_IA"})
    r = client.post("/api/v1/ai/render-decoration", json=RENDER, headers=h)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "FEATURE_IN_DEVELOPMENT"


def test_limite_mensual_de_renders(client, make_user, db):
    user, h = make_user()
    t = db.get(Tenant, user.tenant_id)
    t.max_renders_month = 2
    for _ in range(2):
        modules.record_usage(db, t.id, UsageKind.RENDER)
    db.commit()
    r = client.post("/api/v1/ai/render-decoration", json=RENDER, headers=h)
    assert r.status_code == 429
    assert r.json()["detail"] == {"code": "QUOTA_EXCEEDED", "kind": "RENDER", "limit": 2,
                                  "message": "Llegaste al límite de 2 renders de este mes de tu plan."}


def test_solo_el_platform_owner_administra_planes(client, make_user, owner, db):
    _, h_admin = make_user(role=UserRole.ADMIN)
    body = {"name": "Hacienda Nueva", "modules": ["AMBIENTACION_IA"], "max_users": 2, "max_locations": 1,
            "admin": {"email": "gerente@hacienda.example", "full_name": "Gerente", "password": "segura1234"}}
    # el ADMIN de un salón no puede crear tenants ni activarse módulos
    assert client.post("/api/v1/platform/tenants", json=body, headers=h_admin).status_code == 403
    assert client.get("/api/v1/platform/tenants", headers=h_admin).status_code == 403
    t = client.post("/api/v1/platform/tenants", json=body, headers=owner).json()
    assert t["modules"] == ["CORE", "AMBIENTACION_IA"] and t["users"] == 1 and t["usage_month"] == {"RENDER": 0, "WHATSAPP_MESSAGE": 0}
    r = client.patch(f"/api/v1/platform/tenants/{t['id']}", json={"modules": ["AMBIENTACION_IA", "CROQUIS_2D"], "max_renders_month": 100}, headers=owner)
    assert r.json()["modules"] == ["CORE", "AMBIENTACION_IA", "CROQUIS_2D"] and r.json()["max_renders_month"] == 100
    assert client.patch(f"/api/v1/platform/tenants/{t['id']}", json={"timezone": "Marte/Olympus"}, headers=owner).status_code == 422

    # el nuevo gerente entra a su portal; el dueño de la plataforma no entra al CRM de nadie
    token = client.post("/api/v1/auth/login", json={"email": "gerente@hacienda.example", "password": "segura1234"}).json()["access_token"]
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "ADMIN" and me["tenant"]["name"] == "Hacienda Nueva"
    assert client.get("/api/v1/me", headers=owner).json()["tenant"] is None
    assert client.get("/api/v1/crm/leads", headers=owner).status_code == 403


def test_limites_de_usuarios_y_recintos(client, owner):
    body = {"name": "Chico", "max_users": 1, "max_locations": 1,
            "admin": {"email": "a@chico.example", "full_name": "A", "password": "segura1234"}}
    t = client.post("/api/v1/platform/tenants", json=body, headers=owner).json()
    r = client.post(f"/api/v1/platform/tenants/{t['id']}/users", json={"email": "b@chico.example", "full_name": "B", "password": "segura1234"}, headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "LIMIT_REACHED"
    token = client.post("/api/v1/auth/login", json={"email": "a@chico.example", "password": "segura1234"}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/v1/locations", json={"name": "Salón 1"}, headers=h).status_code == 201
    r = client.post("/api/v1/locations", json={"name": "Salón 2"}, headers=h)
    assert r.status_code == 409 and r.json()["detail"]["message"] == "Tu plan permite hasta 1 recintos."


def test_apagar_un_modulo_no_borra_datos(client, make_user, owner, db):
    user, h = make_user(role=UserRole.ADMIN)
    loc = client.post("/api/v1/locations", json={"name": "Salón"}, headers=h).json()
    client.patch(f"/api/v1/platform/tenants/{user.tenant_id}", json={"modules": []}, headers=owner)
    assert client.post(f"/api/v1/locations/{loc['id']}/photos", headers=h).status_code == 403
    client.patch(f"/api/v1/platform/tenants/{user.tenant_id}", json={"modules": ["AMBIENTACION_IA"]}, headers=owner)
    assert client.get(f"/api/v1/locations/{loc['id']}", headers=h).json()["name"] == "Salón"


def test_la_base_exige_tenant_salvo_al_platform_owner(db):
    db.add(User(tenant_id=None, email="x@y.example", full_name="X", role=UserRole.SALES, password_hash="x"))
    with pytest.raises(IntegrityError):
        db.commit()
