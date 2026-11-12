import jwt

from app.config import JWT_SECRET
from app.models import UserRole


def test_login_correcto_devuelve_token_con_tenant(client, make_user):
    user, _ = make_user(password="clave-segura")
    r = client.post("/api/v1/auth/login", json={"email": user.email, "password": "clave-segura"}, headers={"X-Client-Type": "native"})
    assert r.status_code == 200
    payload = jwt.decode(r.json()["access_token"], JWT_SECRET, algorithms=["HS256"])
    assert payload["tenant_id"] == str(user.tenant_id)
    assert payload["role"] == "SALES"


def test_login_incorrecto_401(client, make_user):
    user, _ = make_user()
    assert client.post("/api/v1/auth/login", json={"email": user.email, "password": "otra"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "nadie@prueba.example", "password": "x"}).status_code == 401


def test_me(client, make_user):
    user, headers = make_user(role=UserRole.ADMIN)
    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200 and r.json()["role"] == "ADMIN"


def test_sin_token_o_token_falso_401(client):
    assert client.get("/api/v1/crm/leads").status_code == 401
    assert client.get("/api/v1/crm/leads", headers={"Authorization": "Bearer basura"}).status_code == 401
    forged = jwt.encode({"sub": "x"}, "otra-clave", algorithm="HS256")
    assert client.get("/api/v1/crm/leads", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_anfitrion_no_entra_al_crm(client, make_user):
    # Operativo §1.1: el CRM es del Administrador y del Ejecutivo
    _, headers = make_user(role=UserRole.HOST)
    assert client.get("/api/v1/crm/leads", headers=headers).status_code == 403
